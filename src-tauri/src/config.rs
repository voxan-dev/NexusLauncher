//! Launcher configuration: one JSON object in the app data folder, written
//! atomically (temp file + rename) under a lock.

use serde_json::{Map, Value};
use std::fs;
use std::path::PathBuf;
use std::sync::Mutex;

pub const DEFAULT_SERVER: &str = "https://bezgelor.com";

pub struct Config {
    path: PathBuf,
    lock: Mutex<()>,
}

impl Config {
    pub fn new(dir: PathBuf) -> Self {
        let _ = fs::create_dir_all(&dir);
        Config { path: dir.join("config.json"), lock: Mutex::new(()) }
    }

    fn read(&self) -> Map<String, Value> {
        fs::read_to_string(&self.path)
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .and_then(|v| v.as_object().cloned())
            .unwrap_or_default()
    }

    pub fn load(&self) -> Map<String, Value> {
        let _g = self.lock.lock().unwrap_or_else(|e| e.into_inner());
        self.read()
    }

    /// Read, change, write — one atomic step for every caller.
    pub fn update<F: FnOnce(&mut Map<String, Value>)>(&self, f: F) -> Map<String, Value> {
        let _g = self.lock.lock().unwrap_or_else(|e| e.into_inner());
        let mut cfg = self.read();
        f(&mut cfg);
        let tmp = self.path.with_extension("json.tmp");
        if let Ok(text) = serde_json::to_string_pretty(&Value::Object(cfg.clone())) {
            if fs::write(&tmp, text).is_ok() {
                let _ = fs::rename(&tmp, &self.path);
            }
        }
        cfg
    }
}

pub fn get_str(cfg: &Map<String, Value>, key: &str) -> Option<String> {
    cfg.get(key).and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()).map(String::from)
}

/// Debug builds (`npm run tauri dev`) talk to a local Bezgelor server by default.
pub const DEV_SERVER: &str = "http://127.0.0.1:4000";

/// The default server: bezgelor.com; in a debug build the local server, or the URL in
/// NEXUS_DEV_SERVER.
pub fn default_server() -> String {
    if cfg!(debug_assertions) {
        std::env::var("NEXUS_DEV_SERVER")
            .ok()
            .map(|s| s.trim().trim_end_matches('/').to_string())
            .filter(|s| allowed_url(s))
            .unwrap_or_else(|| DEV_SERVER.to_string())
    } else {
        DEFAULT_SERVER.to_string()
    }
}

/// HTTP(S) to a loopback address (127.0.0.1, ::1, localhost).
pub fn is_loopback(host: &str) -> bool {
    let h = host.trim_start_matches('[').trim_end_matches(']').to_lowercase();
    h == "localhost" || h.parse::<std::net::IpAddr>().map(|ip| ip.is_loopback()).unwrap_or(false)
}

/// HTTPS; in a debug build also plain HTTP to a loopback address.
pub fn allowed_url(s: &str) -> bool {
    match url::Url::parse(s) {
        Ok(u) if u.scheme() == "https" => true,
        Ok(u) => cfg!(debug_assertions) && u.scheme() == "http" && is_loopback(u.host_str().unwrap_or("")),
        Err(_) => false,
    }
}

/// The server's base URL, no trailing slash; anything not allowed falls back to the default.
/// A debug build reads a saved bezgelor.com (the settings dialog saves it) as "not set".
pub fn server_url(cfg: &Map<String, Value>) -> String {
    match get_str(cfg, "server").map(|s| s.trim_end_matches('/').to_string()) {
        Some(s) if cfg!(debug_assertions) && s == DEFAULT_SERVER => default_server(),
        Some(s) if allowed_url(&s) => s,
        _ => default_server(),
    }
}

pub fn server_host(cfg: &Map<String, Value>) -> String {
    url::Url::parse(&server_url(cfg))
        .ok()
        .and_then(|u| u.host_str().map(|h| h.to_lowercase()))
        .unwrap_or_else(|| "bezgelor.com".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn loopback_and_urls() {
        assert!(is_loopback("127.0.0.1") && is_loopback("localhost") && is_loopback("[::1]"));
        assert!(!is_loopback("bezgelor.com") && !is_loopback("192.168.1.5"));
        assert!(allowed_url("https://bezgelor.com"));
        assert!(!allowed_url("http://bezgelor.com"));
        // tests run as a debug build: plain HTTP only to loopback
        assert!(allowed_url("http://127.0.0.1:4000"));
        assert!(!allowed_url("http://10.0.0.1:4000"));
        let cfg = Map::new();
        assert_eq!(server_host(&cfg), "127.0.0.1");
        let mut saved = Map::new();
        saved.insert("server".into(), Value::from("https://bezgelor.com/"));
        assert_eq!(server_url(&saved), DEV_SERVER);
        saved.insert("server".into(), Value::from("https://other.example/"));
        assert_eq!(server_url(&saved), "https://other.example");
    }
}
