//! HANDIFY desktop : lance le moteur Python, fenêtre principale, panneau flottant, icône, STOP de secours.
use std::io::{Read, Write};
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::Duration;

use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{Manager, RunEvent, State, WebviewUrl, WebviewWindowBuilder};

const PORT: u16 = 8765;

struct EngineProc {
    child: Mutex<Option<Child>>,
    token: String,
    shutting_down: std::sync::atomic::AtomicBool,
}

/// Chien de garde : relance le moteur s'il s'arrête (au plus 5 fois par minute), en journalisant la cause.
fn watchdog(handle: tauri::AppHandle) {
    use std::sync::atomic::Ordering;
    let mut restarts: Vec<std::time::Instant> = Vec::new();
    loop {
        std::thread::sleep(Duration::from_secs(2));
        let st = handle.state::<EngineProc>();
        if st.shutting_down.load(Ordering::SeqCst) {
            return;
        }
        let mut guard = st.child.lock().unwrap();
        let dead = match guard.as_mut() {
            Some(c) => match c.try_wait() {
                Ok(Some(code)) => { log_line(&format!("moteur arrêté : {code}")); true }
                Ok(None) => false,
                Err(e) => { log_line(&format!("état du moteur illisible : {e}")); false }
            },
            None => true,
        };
        if dead {
            restarts.retain(|t| t.elapsed() < Duration::from_secs(60));
            if restarts.len() >= 5 {
                log_line("moteur relancé 5 fois en 1 minute : abandon, voir engine-console.log");
                *guard = None;
                continue;
            }
            restarts.push(std::time::Instant::now());
            *guard = spawn_engine(&st.token).map_err(|e| log_line(&format!("relance impossible : {e}"))).ok();
        }
    }
}

fn engine_dir() -> PathBuf {
    std::env::var("HANDIFY_ENGINE_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../../engine")))
}

fn app_dir() -> PathBuf {
    let base = std::env::var("APPDATA").map(PathBuf::from).unwrap_or_else(|_| std::env::temp_dir());
    let d = base.join("Handify");
    let _ = std::fs::create_dir_all(&d);
    d
}

fn log_line(msg: &str) {
    use std::io::Write as _;
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(app_dir().join("desktop.log")) {
        let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
        let _ = writeln!(f, "{t} {msg}");
    }
}

fn spawn_engine(token: &str) -> std::io::Result<Child> {
    let dir = engine_dir();
    let console = std::fs::OpenOptions::new().create(true).append(true).open(app_dir().join("engine-console.log"))?;
    let mut cmd = Command::new(dir.join(".venv").join("Scripts").join("python.exe"));
    cmd.args(["-m", "handify", "--port", &PORT.to_string()])
        .current_dir(&dir)
        .env("HANDIFY_TOKEN", token)
        .env("PYTHONUNBUFFERED", "1")
        .env("HANDIFY_PARENT_PID", std::process::id().to_string())
        .stdin(std::process::Stdio::null())
        .stdout(console.try_clone()?)
        .stderr(console);
    log_line(&format!("lancement du moteur depuis {}", dir.display()));
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    cmd.spawn()
}

/// POST minimal vers le moteur, avec délai court. true si HTTP 200.
fn post_engine(path: &str, token: &str) -> bool {
    let addr = format!("127.0.0.1:{PORT}").parse().unwrap();
    let Ok(mut s) = TcpStream::connect_timeout(&addr, Duration::from_millis(300)) else { return false };
    let _ = s.set_read_timeout(Some(Duration::from_millis(500)));
    let req = format!(
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nx-handify-token: {token}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    );
    if s.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 16];
    matches!(s.read(&mut buf), Ok(n) if n >= 12 && &buf[9..12] == b"200")
}

#[cfg(windows)]
fn release_mouse_buttons() {
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
    unsafe {
        let mut inputs: [INPUT; 2] = std::mem::zeroed();
        for (i, flag) in [MOUSEEVENTF_LEFTUP, MOUSEEVENTF_RIGHTUP].into_iter().enumerate() {
            inputs[i].r#type = INPUT_MOUSE;
            inputs[i].Anonymous.mi.dwFlags = flag;
        }
        SendInput(2, inputs.as_ptr(), std::mem::size_of::<INPUT>() as i32);
    }
}
#[cfg(not(windows))]
fn release_mouse_buttons() {}

/// STOP : on demande au moteur ; s'il ne répond pas, on relâche la souris nous-mêmes et on coupe le moteur.
fn do_emergency_stop(state: &EngineProc) -> &'static str {
    if post_engine("/control/stop", &state.token) {
        return "stopped";
    }
    release_mouse_buttons();
    if let Some(mut c) = state.child.lock().unwrap().take() {
        let _ = c.kill();
    }
    "engine_killed"
}

#[tauri::command]
fn engine_info(state: State<EngineProc>) -> serde_json::Value {
    serde_json::json!({ "port": PORT, "token": state.token })
}

#[tauri::command]
fn emergency_stop(state: State<EngineProc>) -> String {
    do_emergency_stop(&state).to_string()
}

#[tauri::command]
fn restart_engine(state: State<EngineProc>) -> Result<(), String> {
    let mut guard = state.child.lock().unwrap();
    if let Some(mut c) = guard.take() {
        let _ = c.kill();
        let _ = c.wait();
    }
    *guard = Some(spawn_engine(&state.token).map_err(|e| e.to_string())?);
    Ok(())
}

#[tauri::command]
fn toggle_overlay(app: tauri::AppHandle) {
    if let Some(w) = app.get_webview_window("overlay") {
        if w.is_visible().unwrap_or(false) { let _ = w.hide(); } else { let _ = w.show(); }
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let token = uuid::Uuid::new_v4().simple().to_string();
    let child = spawn_engine(&token).ok();
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(EngineProc { child: Mutex::new(child), token, shutting_down: false.into() })
        .setup(|app| {
            let handle = app.handle().clone();
            std::thread::spawn(move || watchdog(handle));
            // panneau flottant : toujours visible, sans bordure, hors barre des tâches
            let overlay = WebviewWindowBuilder::new(app, "overlay", WebviewUrl::App("index.html?view=overlay".into()))
                .title("HANDIFY")
                .inner_size(300.0, 128.0)
                .resizable(false)
                .decorations(false)
                .always_on_top(true)
                .skip_taskbar(true)
                .build()?;
            if let Ok(Some(m)) = overlay.current_monitor() {
                let size = m.size();
                let scale = m.scale_factor();
                let x = size.width as f64 / scale - 316.0;
                let _ = overlay.set_position(tauri::LogicalPosition::new(x, 16.0));
            }

            let stop = MenuItem::with_id(app, "stop", "STOP (Ctrl+Alt+Échap)", true, None::<&str>)?;
            let show = MenuItem::with_id(app, "show", "Ouvrir HANDIFY", true, None::<&str>)?;
            let panel = MenuItem::with_id(app, "panel", "Afficher / masquer le panneau", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quitter", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&stop, &show, &panel, &quit])?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("HANDIFY")
                .menu(&menu)
                .on_menu_event(|app, ev| match ev.id.as_ref() {
                    "stop" => { do_emergency_stop(&app.state::<EngineProc>()); }
                    "show" => if let Some(w) = app.get_webview_window("main") { let _ = w.show(); let _ = w.set_focus(); },
                    "panel" => toggle_overlay(app.clone()),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .build(app)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![engine_info, emergency_stop, restart_engine, toggle_overlay])
        .build(tauri::generate_context!())
        .expect("erreur au démarrage de HANDIFY");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            let st = app.state::<EngineProc>();
            st.shutting_down.store(true, std::sync::atomic::Ordering::SeqCst);
            post_engine("/control/stop", &st.token);
            if let Some(mut c) = st.child.lock().unwrap().take() {
                let _ = c.kill();
                let _ = c.wait();
            }
        }
    });
}
