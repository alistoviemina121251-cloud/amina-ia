//! Application de bureau AMINA IA (Tauri 2).
//!
//! La fenêtre charge l'interface : `frontend/out` (export statique) une fois construite,
//! `http://localhost:3100` en développement. Au démarrage, l'application lance le moteur local
//! Python (`backend.rs`), et l'arrête en quittant. Le moteur n'écoute que sur 127.0.0.1.

mod backend;
mod system;

use std::path::Path;
use std::sync::Mutex;

use tauri::webview::NewWindowResponse;
use tauri::{Manager, RunEvent, Url, WebviewWindowBuilder};

use backend::{Backend, DEFAULT_PORT, Layout};

/// Nom de classe de la fenêtre (`tauri.conf.json`), pour la retrouver si l'application est lancée une deuxième fois.
const WINDOW_CLASS: &str = "AminaIaStudio";

/// Moteur lancé par l'application (`None` s'il tournait déjà ou n'a pas pu démarrer).
struct Engine(Mutex<Option<Backend>>);

/// Vrai pour les adresses de l'interface AMINA ; la fenêtre ne navigue nulle part ailleurs.
fn is_app_url(url: &Url) -> bool {
    match (url.scheme(), url.host_str()) {
        ("tauri", _) => true,
        ("http" | "https", Some("tauri.localhost")) => true,
        ("http", Some("localhost")) => cfg!(dev) && url.port() == Some(3100),
        _ => false,
    }
}

/// Ouvre un lien externe (licences, sites des projets) dans le navigateur par défaut.
fn open_in_browser(url: &Url) {
    if !matches!(url.scheme(), "http" | "https") {
        log::warn!("Lien refusé : {url}");
        return;
    }
    match tauri_plugin_opener::open_url(url.as_str(), None::<&str>) {
        Ok(()) => log::info!("Lien ouvert dans le navigateur : {url}"),
        Err(error) => log::error!("Impossible d'ouvrir {url} : {error}"),
    }
}

/// Donne à l'interface l'adresse du moteur et l'emplacement de son journal, avant tout autre script de la page.
fn page_settings(port: u16, engine_log: &Path) -> String {
    let settings = serde_json::json!({
        "api": format!("http://127.0.0.1:{port}"),
        "log": engine_log.to_string_lossy(),
    });
    format!("window.__AMINA_DESKTOP__ = Object.freeze({settings});")
}

/// Crée la fenêtre décrite dans `tauri.conf.json` (`create: false`) avec les règles de navigation.
fn create_main_window(app: &tauri::App, settings: String) -> tauri::Result<()> {
    let config = &app.config().app.windows[0];
    WebviewWindowBuilder::from_config(app.handle(), config)?
        .initialization_script(settings)
        .on_navigation(|url| {
            let allowed = is_app_url(url);
            if !allowed {
                open_in_browser(url);
            }
            allowed
        })
        .on_new_window(|url, _features| {
            open_in_browser(&url);
            NewWindowResponse::Deny
        })
        .build()?;
    Ok(())
}

/// Lance le moteur et renvoie le port où l'interface le trouvera. Un échec n'empêche pas la fenêtre de s'ouvrir :
/// l'interface explique alors quoi faire.
fn start_engine(layout: Option<&Layout>, log_file: &Path) -> (Option<Backend>, u16) {
    let Some(layout) = layout else {
        log::error!("Moteur local introuvable à côté de l'application : réinstallez AMINA IA");
        return (None, DEFAULT_PORT);
    };
    let port = if layout.is_bundled() {
        backend::choose_port()
    } else if backend::responds(DEFAULT_PORT) {
        log::info!("Moteur de développement déjà actif sur 127.0.0.1:{DEFAULT_PORT}");
        return (None, DEFAULT_PORT);
    } else {
        DEFAULT_PORT
    };
    match Backend::start(layout, port, log_file) {
        Ok(engine) => {
            log::info!(
                "Moteur local lancé sur le port {port} (processus {})",
                engine.id()
            );
            (Some(engine), port)
        }
        Err(error) => {
            log::error!("Impossible de lancer le moteur local {layout:?} : {error}");
            (None, port)
        }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let context = tauri::generate_context!();
    if !cfg!(dev) && system::is_already_open(&context.config().identifier) {
        system::show_window(WINDOW_CLASS);
        return;
    }
    let application = tauri::Builder::default()
        .setup(|app| {
            app.handle().plugin(
                tauri_plugin_log::Builder::default()
                    .level(log::LevelFilter::Info)
                    .timezone_strategy(tauri_plugin_log::TimezoneStrategy::UseLocal)
                    .build(),
            )?;
            let engine_log = app.path().app_log_dir()?.join("moteur.log");
            let layout = Layout::find(app.path().resource_dir().ok().as_deref());
            let (engine, port) = start_engine(layout.as_ref(), &engine_log);
            app.manage(Engine(Mutex::new(engine)));
            create_main_window(app, page_settings(port, &engine_log))?;
            Ok(())
        })
        .build(context);
    match application {
        Ok(app) => app.run(|app, event| {
            if let RunEvent::Exit = event
                && let Some(state) = app.try_state::<Engine>()
                && let Ok(mut engine) = state.0.lock()
            {
                drop(engine.take());
            }
        }),
        Err(error) => system::show_error(&format!(
            "AMINA IA ne peut pas ouvrir sa fenêtre. Relancez l'installateur : il réinstalle WebView2 si besoin.\n\n\
             AMINA IA cannot open its window. Run the installer again: it reinstalls WebView2 if needed.\n\n{error}"
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn url(value: &str) -> Url {
        Url::parse(value).unwrap()
    }

    #[test]
    fn interface_is_allowed() {
        assert!(is_app_url(&url("http://tauri.localhost/models/")));
        assert!(is_app_url(&url("tauri://localhost/")));
    }

    #[test]
    fn other_sites_are_refused() {
        assert!(!is_app_url(&url("https://huggingface.co/")));
        assert!(!is_app_url(&url("http://tauri.localhost.example.com/")));
        assert!(!is_app_url(&url("http://127.0.0.1:8100/docs")));
        assert!(!is_app_url(&url("file:///C:/Windows/")));
    }

    #[test]
    fn page_settings_are_valid_javascript() {
        let script = page_settings(50_000, Path::new(r#"C:\Users\Élodie "test"\moteur.log"#));
        assert_eq!(
            script,
            r#"window.__AMINA_DESKTOP__ = Object.freeze({"api":"http://127.0.0.1:50000","log":"C:\\Users\\Élodie \"test\"\\moteur.log"});"#
        );
    }

    #[test]
    fn window_class_is_the_configured_one() {
        let config: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        assert_eq!(config["app"]["windows"][0]["windowClassname"], WINDOW_CLASS);
    }
}
