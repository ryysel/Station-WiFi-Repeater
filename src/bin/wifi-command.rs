//! A separate one-shot plugin: Luna replaces a running invocation of the same ID.
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use station_wifi_repeater::{runtime, Frame, MAX_FRAME};
use std::{
    io::{self, Read, Write},
    net::Shutdown,
    os::unix::net::UnixStream,
    time::Duration,
};

fn exchange(msg: &str) -> io::Result<String> {
    let mut pipe = UnixStream::connect(runtime().join("control.sock"))?;
    pipe.set_read_timeout(Some(Duration::from_secs(42)))?;
    pipe.set_write_timeout(Some(Duration::from_secs(2)))?;
    pipe.write_all(msg.as_bytes())?;
    pipe.shutdown(Shutdown::Write)?;
    let mut response = String::new();
    pipe.take(8192).read_to_string(&mut response)?;
    Ok(response)
}
fn main() {
    let mut args = std::env::args().skip(1);
    let Some(arg) = args.next() else { return };
    if arg.len() as u64 > MAX_FRAME || args.next().is_some() {
        return;
    }
    let Ok(frame) = serde_json::from_str::<Frame>(&arg) else {
        return;
    };
    let (phase, key) = match &frame {
        Frame::Hello { client } => ("hello", client),
        Frame::Box { server, .. } => ("box", server),
    };
    if !matches!(B64.decode(key),Ok(bytes) if bytes.len()==32) {
        return;
    }
    // The relay cannot decrypt a reply. Never include a raw socket error in logs.
    let answer = exchange(&arg).unwrap_or_default();
    let safe = if !answer.is_empty() && answer.len() < 8192 && B64.decode(&answer).is_ok() {
        &answer
    } else {
        "-"
    };
    println!("WF1 {phase} {key} {safe}");
}
