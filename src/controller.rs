use serde::Deserialize;
use serde_json::{json, Value};
use std::{
    io::Write,
    process::{Child, Command, Stdio},
    time::{Duration, Instant},
};
use zeroize::{Zeroize, ZeroizeOnDrop, Zeroizing};

pub fn report() -> Value {
    let mut r = crate::wifi_radio::scan();
    r["probe_allowed"] = json!(r["status"] == "matched");
    r["trial"] = json!("none");
    if r["probe_allowed"] == true {
        r["strategy"] = json!(match r["module"].as_str() {
            Some("w2l" | "dhd") => "stock-first",
            Some("moal") => "counters-only",
            _ => "lab-patch",
        });
    }
    r
}
// These are the only factory combinations with physical WPA2, DHCP and
// bidirectional NAT evidence. scan() checks the full fingerprint, not just
// the printed model/build. Never trust a profile inherited from the launcher.
fn stock_profile(r: &Value) -> &'static str {
    if r["status"] != "matched" {
        return "";
    }
    match (
        r["board"].as_str(),
        r["module"].as_str(),
        r["build"].as_str(),
    ) {
        (Some("yandexmini2"), Some("sprdwl_ng"), Some("4829677713")) => "unisoc44",
        (Some("plum"), Some("vlsicomm"), Some("4795647582")) => "w1-8",
        (Some("plumnc"), Some("vlsicomm"), Some("4794654278"))
        | (Some("station2"), Some("vlsicomm"), Some("4829676385")) => "w1-44",
        _ => "",
    }
}
fn helper(name: &str) -> Option<Command> {
    let mut cmd = Command::new(
        std::env::current_exe()
            .ok()?
            .parent()?
            .join("controller")
            .join(name),
    );
    cmd.env_remove("WIFI_STOCK_PROFILE");
    if name == "control" {
        cmd.env(
            "WIFI_STOCK_PROFILE",
            stock_profile(&crate::wifi_radio::scan()),
        );
    }
    cmd.env_remove("LUNA_API_TOKEN")
        .env("WIFI_ENGINE_PID", std::process::id().to_string())
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    Some(cmd)
}
pub fn restore() -> Option<Child> {
    helper("control")?.arg("restore").spawn().ok()
}
pub fn shutdown() {
    let _ = call("shutdown", b"");
}
fn wait(mut child: Child, secs: u64) -> Option<std::process::Output> {
    let start = Instant::now();
    while child.try_wait().ok()?.is_none() {
        if start.elapsed() > Duration::from_secs(secs) {
            let _ = child.kill();
            let _ = child.wait();
            return None;
        }
        std::thread::sleep(Duration::from_millis(40));
    }
    child.wait_with_output().ok()
}
fn call(action: &str, input: &[u8]) -> Option<Value> {
    let mut child = helper("control")?
        .arg(action)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .ok()?;
    let wrote = child.stdin.take()?.write_all(input);
    let result = wait(child, 30)?;
    wrote.ok()?;
    let value: Value = serde_json::from_slice(&result.stdout).ok()?;
    (value.is_object() && (result.status.success() || value["error"].is_string())).then_some(value)
}
fn probe(ko: &str) -> Option<Value> {
    let mut r = report();
    if r["probe_allowed"] != true || r["fingerprint"]["ko"] != ko {
        return None;
    }
    let status = wait(helper("sta-cap")?.arg("wlan0").spawn().ok()?, 8)?.status;
    if report() != r {
        return None;
    }
    r["guarded_probe"] = json!(match status.code() {
        Some(0) => "rejected",
        Some(10) => "not-rejected",
        _ => "inconclusive",
    });
    Some(r)
}
#[derive(Deserialize, Zeroize, ZeroizeOnDrop)]
#[serde(deny_unknown_fields)]
struct Trial {
    mode: String,
    ssid: String,
    password: String,
}
#[derive(Deserialize)]
#[serde(tag = "action", rename_all = "lowercase", deny_unknown_fields)]
enum Request {
    Radio,
    Probe {
        ko: String,
    },
    Status,
    Trial {
        settings: Trial,
    },
    Confirm {
        session: String,
        #[serde(default)]
        remember: bool,
    },
    Stop {
        session: String,
    },
    Forget {
        session: String,
    },
}
fn config(t: &Trial) -> Option<Zeroizing<String>> {
    if t.mode != "nat"
        || !(1..=32).contains(&t.ssid.len())
        || t.ssid.trim() != t.ssid
        || t.ssid.chars().any(char::is_control)
        || !(8..=63).contains(&t.password.len())
        || !t.password.bytes().all(|b| (32..=126).contains(&b))
    {
        return None;
    }
    let mut key = Zeroizing::new([0u8; 32]);
    ring::pbkdf2::derive(
        ring::pbkdf2::PBKDF2_HMAC_SHA1,
        std::num::NonZeroU32::new(4096).unwrap(),
        t.ssid.as_bytes(),
        t.password.as_bytes(),
        &mut *key,
    );
    use std::fmt::Write;
    let mut buf = Zeroizing::new(String::with_capacity(98));
    writeln!(buf, "{}", t.ssid).ok()?;
    for byte in key.iter() {
        write!(buf, "{byte:02x}").ok()?;
    }
    buf.push('\n');
    Some(buf)
}
fn session_call(action: &str, id: &str) -> Option<Value> {
    if id.len() != 36
        || !id.bytes().enumerate().all(|(i, c)| {
            if matches!(i, 8 | 13 | 18 | 23) {
                c == b'-'
            } else {
                c.is_ascii_hexdigit()
            }
        })
    {
        return None;
    }
    call(action, format!("{id}\n").as_bytes())
}
pub fn dispatch(body: &[u8]) -> Value {
    let invalid = || json!({"error":"Invalid Wi-Fi settings","stage":"preflight"});
    let Ok(req) = serde_json::from_slice(body) else {
        return invalid();
    };
    match req {
        Request::Radio => Some(report()),
        Request::Probe { ko } => probe(&ko),
        Request::Status => call("status", b""),
        Request::Trial { settings } => {
            let Some(input) = config(&settings) else {
                return invalid();
            };
            drop(settings);
            call("start-psk", input.as_bytes())
        }
        Request::Confirm { session, remember } => {
            session_call(if remember { "confirm-saved" } else { "confirm" }, &session)
        }
        Request::Stop { session } => session_call("stop", &session),
        Request::Forget { session } => session_call("forget", &session),
    }
    .unwrap_or_else(|| json!({"error":"Wi-Fi controller unavailable"}))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn stock_profile_requires_exact_match() {
        let mut r = json!({"status":"matched", "board":"station2", "module":"vlsicomm", "build":"4829676385"});
        assert_eq!(stock_profile(&r), "w1-44");
        r["status"] = json!("binding-mismatch");
        assert_eq!(stock_profile(&r), "");
        r["status"] = json!("matched");
        r["build"] = json!("4794649087");
        assert_eq!(stock_profile(&r), "");
        r["module"] = json!("moal");
        assert_eq!(stock_profile(&r), "");
    }
    #[test]
    fn ieee_key_and_input_validation() {
        let mut t = Trial {
            mode: "nat".into(),
            ssid: "IEEE".into(),
            password: "password".into(),
        };
        assert_eq!(
            config(&t).unwrap().as_str(),
            "IEEE\nf42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e\n"
        );
        t.mode = "bridge".into();
        assert!(config(&t).is_none());
        t.mode = "nat".into();
        t.ssid.push('\n');
        assert!(config(&t).is_none());
        assert!(serde_json::from_str::<Request>(
            r#"{"action":"confirm","session":"x","remember":"false"}"#
        )
        .is_err());
        assert!(session_call("stop", "x\n").is_none());
    }
}
