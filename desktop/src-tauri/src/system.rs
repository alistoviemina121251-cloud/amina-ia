//! Ce que la bibliothèque standard ne sait pas demander à Windows : lier la vie du moteur à celle de l'application,
//! n'ouvrir qu'une seule fenêtre, et afficher une erreur quand l'interface elle-même ne peut pas s'ouvrir.

#[cfg(windows)]
mod windows {
    use std::os::windows::io::AsRawHandle;
    use std::process::Child;
    use std::ptr::{null, null_mut};

    use windows_sys::Win32::Foundation::{CloseHandle, ERROR_ALREADY_EXISTS, GetLastError, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JobObjectExtendedLimitInformation,
        SetInformationJobObject,
    };
    use windows_sys::Win32::System::Threading::CreateMutexW;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        FindWindowW, IsIconic, MB_ICONERROR, MB_OK, MessageBoxW, SW_RESTORE, SetForegroundWindow,
        ShowWindow,
    };

    fn wide(text: &str) -> Vec<u16> {
        text.encode_utf16().chain([0]).collect()
    }

    /// Objet « job » de Windows : quand il se ferme, même parce que l'application a été arrêtée de force, Windows termine le
    /// programme qu'il contient et tous ceux que ce programme a lancés.
    pub struct KillOnClose(HANDLE);

    // SAFETY : un identifiant de job peut être fermé depuis n'importe quel fil d'exécution.
    unsafe impl Send for KillOnClose {}

    impl KillOnClose {
        pub fn new(child: &Child) -> std::io::Result<Self> {
            // SAFETY : les pointeurs désignent des valeurs locales valides pendant chaque appel ; `job` ferme l'identifiant.
            unsafe {
                let handle = CreateJobObjectW(null(), null());
                if handle.is_null() {
                    return Err(std::io::Error::last_os_error());
                }
                let job = Self(handle);
                let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let size = size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32;
                if SetInformationJobObject(
                    handle,
                    JobObjectExtendedLimitInformation,
                    (&raw const limits).cast(),
                    size,
                ) == 0
                    || AssignProcessToJobObject(handle, child.as_raw_handle()) == 0
                {
                    return Err(std::io::Error::last_os_error());
                }
                Ok(job)
            }
        }
    }

    impl Drop for KillOnClose {
        fn drop(&mut self) {
            // SAFETY : l'identifiant vient de `CreateJobObjectW` et n'est fermé qu'ici.
            unsafe { CloseHandle(self.0) };
        }
    }

    /// Vrai si AMINA est déjà ouverte dans cette session : deux moteurs ne doivent pas écrire dans la même base de projets.
    /// Le verrou reste tenu jusqu'à la fin du programme.
    pub fn is_already_open(name: &str) -> bool {
        let name = wide(&format!("Local\\{name}"));
        // SAFETY : `name` est une chaîne terminée par zéro, valide pendant l'appel.
        unsafe {
            !CreateMutexW(null(), 0, name.as_ptr()).is_null()
                && GetLastError() == ERROR_ALREADY_EXISTS
        }
    }

    /// Met au premier plan la fenêtre déjà ouverte.
    pub fn show_window(class: &str) {
        let class = wide(class);
        // SAFETY : `class` est une chaîne terminée par zéro ; une fenêtre absente donne un identifiant nul, testé.
        unsafe {
            let window = FindWindowW(class.as_ptr(), null());
            if !window.is_null() {
                if IsIconic(window) != 0 {
                    ShowWindow(window, SW_RESTORE);
                }
                SetForegroundWindow(window);
            }
        }
    }

    pub fn show_error(message: &str) {
        let (text, title) = (wide(message), wide("AMINA IA"));
        // SAFETY : les deux chaînes sont terminées par zéro et valides pendant l'appel.
        unsafe {
            MessageBoxW(
                null_mut(),
                text.as_ptr(),
                title.as_ptr(),
                MB_OK | MB_ICONERROR,
            )
        };
    }
}

#[cfg(not(windows))]
mod other {
    use std::process::Child;

    pub struct KillOnClose;

    impl KillOnClose {
        pub fn new(_: &Child) -> std::io::Result<Self> {
            Ok(Self)
        }
    }

    pub fn is_already_open(_: &str) -> bool {
        false
    }

    pub fn show_window(_: &str) {}

    pub fn show_error(message: &str) {
        eprintln!("{message}");
    }
}

#[cfg(not(windows))]
pub use other::*;
#[cfg(windows)]
pub use windows::*;
