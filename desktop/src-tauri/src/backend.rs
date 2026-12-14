//! Le moteur local Python : où le trouver, sur quel port, et comment le lancer sans jamais le laisser derrière soi.

use std::net::{Ipv4Addr, SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::Duration;

use crate::system::KillOnClose;

pub const DEFAULT_PORT: u16 = 8100;
/// Dossier du moteur embarqué, préparé par `scripts/build-runtime.py` et copié par l'installateur à côté de l'application.
const RUNTIME_DIR: &str = "amina-runtime";
/// Dossier personnel d'AMINA. Il est séparé du programme : une mise à jour ou une désinstallation n'y touche pas.
const HOME_DIR: &str = "AMINA IA";

/// Le code et le Python du moteur, et le dossier où il range ses données.
#[derive(Debug, PartialEq)]
pub struct Layout {
    python: PathBuf,
    backend: PathBuf,
    /// `None` en développement : le moteur utilise `data/` et `engine/` du projet.
    home: Option<PathBuf>,
}

impl Layout {
    /// `AMINA_BACKEND_DIR` d'abord, puis le moteur embarqué, puis (en développement seulement) celui du projet.
    pub fn find(resources: Option<&Path>) -> Option<Self> {
        if let Some(dir) = std::env::var_os("AMINA_BACKEND_DIR") {
            return Some(Self::project(PathBuf::from(dir)));
        }
        if let Some(layout) =
            resources.and_then(|dir| Self::bundled(&dir.join(RUNTIME_DIR), home_dir()?))
        {
            return Some(layout);
        }
        // Compilé seulement en développement : l'application publiée ne contient aucun chemin de l'ordinateur de construction.
        #[cfg(dev)]
        return Some(Self::project(
            Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("..")
                .join("..")
                .join("backend"),
        ));
        #[cfg(not(dev))]
        None
    }

    fn bundled(runtime: &Path, home: PathBuf) -> Option<Self> {
        let runtime = plain(runtime);
        let layout = Self {
            python: runtime.join("python").join("python.exe"),
            backend: runtime.join("app").join("backend"),
            home: Some(home),
        };
        (layout.python.is_file() && layout.backend.join("app").is_dir()).then_some(layout)
    }

    fn project(backend: PathBuf) -> Self {
        let venv = backend.join(".venv");
        let python = if cfg!(windows) {
            venv.join("Scripts").join("python.exe")
        } else {
            venv.join("bin").join("python")
        };
        Self {
            python,
            backend,
            home: None,
        }
    }

    /// Vrai pour l'application installée. Elle a toujours son propre moteur, dans la même version qu'elle.
    pub fn is_bundled(&self) -> bool {
        self.home.is_some()
    }

    fn command(&self, port: u16) -> Command {
        let mut command = Command::new(&self.python);
        if let Some(home) = &self.home {
            // -E -s : ignore un autre Python réglé sur l'ordinateur. -B : n'écrit rien dans le dossier du programme.
            command.args(["-E", "-s", "-B", "-X", "utf8"]);
            // Seule la fenêtre de l'application peut modifier quelque chose, pas une page de développement.
            command.env(
                "AMINA_ALLOWED_ORIGINS",
                "http://tauri.localhost,tauri://localhost",
            );
            for (name, folder) in [("AMINA_DATA_DIR", "data"), ("AMINA_ENGINE_DIR", "engine")] {
                if std::env::var_os(name).is_none() {
                    command.env(name, home.join(folder));
                }
            }
        }
        command
            .args(["-m", "app"])
            .current_dir(&self.backend)
            .env("AMINA_PORT", port.to_string());
        command
    }
}

/// Tauri donne les chemins sous la forme `\\?\C:\…`, que Blender et d'autres programmes ne comprennent pas.
fn plain(path: &Path) -> PathBuf {
    path.to_str()
        .and_then(|text| text.strip_prefix(r"\\?\"))
        .filter(|text| !text.starts_with("UNC"))
        .map_or_else(|| path.to_path_buf(), PathBuf::from)
}

/// `AMINA_HOME`, sinon le dossier « AMINA IA » de l'utilisateur, facile à retrouver et jamais synchronisé par OneDrive.
fn home_dir() -> Option<PathBuf> {
    std::env::var_os("AMINA_HOME")
        .filter(|value| !value.is_empty())
        .map(PathBuf::from)
        .or_else(|| std::env::home_dir().map(|dir| dir.join(HOME_DIR)))
}

pub fn responds(port: u16) -> bool {
    let address = SocketAddr::from((Ipv4Addr::LOCALHOST, port));
    TcpStream::connect_timeout(&address, Duration::from_millis(300)).is_ok()
}

/// Le port habituel s'il est libre, sinon un autre. Sur certains ordinateurs, un logiciel ou Windows lui-même (Hyper-V,
/// Docker) occupe ou réserve le port 8100 ; un autre utilisateur de l'ordinateur peut aussi avoir AMINA ouverte.
pub fn choose_port() -> u16 {
    let can_listen = |port: u16| {
        TcpListener::bind((Ipv4Addr::LOCALHOST, port)).and_then(|socket| socket.local_addr())
    };
    if !responds(DEFAULT_PORT) && can_listen(DEFAULT_PORT).is_ok() {
        return DEFAULT_PORT;
    }
    can_listen(0).map_or(DEFAULT_PORT, |address| address.port())
}

/// Le moteur lancé par l'application. Windows l'arrête avec elle, même si elle est fermée de force.
pub struct Backend {
    child: Child,
    _guard: KillOnClose,
}

impl Backend {
    /// La sortie du moteur va dans un fichier : l'application publiée n'a pas de console, et Python ne doit pas hériter de
    /// sorties inexistantes.
    pub fn start(layout: &Layout, port: u16, log_file: &Path) -> std::io::Result<Self> {
        if let Some(parent) = log_file.parent() {
            std::fs::create_dir_all(parent)?;
        }
        let output = std::fs::File::create(log_file)?;
        let mut command = layout.command(port);
        command
            .stdin(Stdio::null())
            .stdout(output.try_clone()?)
            .stderr(output);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            // Pas de fenêtre de console supplémentaire pour le moteur.
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        let mut child = command.spawn()?;
        match KillOnClose::new(&child) {
            Ok(guard) => Ok(Self {
                child,
                _guard: guard,
            }),
            Err(error) => {
                let _ = child.kill();
                Err(error)
            }
        }
    }

    pub fn id(&self) -> u32 {
        self.child.id()
    }
}

impl Drop for Backend {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn variables(command: &Command) -> Vec<(String, String)> {
        command
            .get_envs()
            .map(|(name, value)| {
                (
                    name.to_string_lossy().into(),
                    value.unwrap_or_default().to_string_lossy().into(),
                )
            })
            .collect()
    }

    #[test]
    fn development_uses_the_project_backend() {
        let layout = Layout::find(None).unwrap();
        assert!(layout.backend.join("app").join("__main__.py").is_file());
        assert!(!layout.is_bundled());
        let command = layout.command(8100);
        assert_eq!(command.get_args().collect::<Vec<_>>(), ["-m", "app"]);
        assert_eq!(
            variables(&command),
            [("AMINA_PORT".to_string(), "8100".to_string())]
        );
    }

    #[test]
    fn verbatim_windows_paths_are_simplified() {
        assert_eq!(plain(Path::new(r"\\?\C:\a b\c")), Path::new(r"C:\a b\c"));
        assert_eq!(plain(Path::new(r"C:\a")), Path::new(r"C:\a"));
        assert_eq!(
            plain(Path::new(r"\\?\UNC\pc\a")),
            Path::new(r"\\?\UNC\pc\a")
        );
    }

    #[test]
    fn installed_application_keeps_data_out_of_its_folder() {
        let root = std::env::temp_dir().join(format!("amina-layout-{}", std::process::id()));
        let runtime = root.join(RUNTIME_DIR);
        assert_eq!(
            Layout::bundled(&runtime, root.join("maison")),
            None,
            "moteur embarqué absent"
        );
        std::fs::create_dir_all(runtime.join("python")).unwrap();
        std::fs::create_dir_all(runtime.join("app").join("backend").join("app")).unwrap();
        std::fs::write(runtime.join("python").join("python.exe"), b"").unwrap();

        let layout = Layout::bundled(&runtime, root.join("maison")).unwrap();
        assert!(layout.is_bundled());
        let command = layout.command(50_000);
        let variables = variables(&command);
        let data = root
            .join("maison")
            .join("data")
            .to_string_lossy()
            .into_owned();
        assert!(variables.contains(&("AMINA_DATA_DIR".to_string(), data)));
        assert!(variables.contains(&("AMINA_PORT".to_string(), "50000".to_string())));
        assert!(
            !variables
                .iter()
                .any(|(_, value)| value.contains("localhost:3100"))
        );
        std::fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn another_port_is_chosen_when_the_usual_one_is_taken() {
        // Peut déjà être pris par un moteur de développement : le résultat attendu est le même.
        let _taken = TcpListener::bind((Ipv4Addr::LOCALHOST, DEFAULT_PORT));
        let port = choose_port();
        assert_ne!(port, DEFAULT_PORT);
        assert!(TcpListener::bind((Ipv4Addr::LOCALHOST, port)).is_ok());
    }

    #[cfg(windows)]
    #[test]
    fn a_program_never_outlives_its_guard() {
        let mut child = Command::new("ping")
            .args(["-n", "30", "127.0.0.1"])
            .stdout(Stdio::null())
            .spawn()
            .unwrap();
        let guard = KillOnClose::new(&child).unwrap();
        assert!(child.try_wait().unwrap().is_none());
        let closed = std::time::Instant::now();
        drop(guard);
        child.wait().unwrap();
        // Laissé libre, il aurait duré 29 secondes.
        assert!(closed.elapsed() < Duration::from_secs(5));
    }
}
