//! Luna supervises this process. No TCP listener and no modified Luna runtime.
mod controller;
mod transport;
mod wifi_radio;
use station_wifi_repeater::{runtime, MAX_FRAME};
use std::{
    fs,
    io::{self, Read, Write},
    os::unix::{
        fs::{DirBuilderExt, MetadataExt},
        net::{UnixListener, UnixStream},
    },
    sync::atomic::{AtomicBool, Ordering},
    time::Duration,
};

static EXIT: AtomicBool = AtomicBool::new(false);
extern "C" fn stop(_: libc::c_int) {
    EXIT.store(true, Ordering::Relaxed);
}
fn serve(mut stream: UnixStream, tickets: &mut transport::Tickets) -> io::Result<()> {
    stream.set_read_timeout(Some(Duration::from_secs(2)))?;
    stream.set_write_timeout(Some(Duration::from_secs(2)))?;
    let mut raw = Vec::new();
    (&stream).take(MAX_FRAME + 1).read_to_end(&mut raw)?;
    if raw.len() as u64 <= MAX_FRAME && !EXIT.load(Ordering::Relaxed) {
        if let Ok(frame) = serde_json::from_slice(&raw) {
            if let Some(reply) = tickets.handle(frame, controller::dispatch) {
                stream.write_all(reply.as_bytes())?;
            }
        }
    }
    Ok(())
}
fn main() -> io::Result<()> {
    let mut args = std::env::args().skip(1);
    if let Some(mode) = args.next() {
        if mode != "radio-report" || args.next().is_some() {
            std::process::exit(2)
        }
        println!("{}", controller::report());
        return Ok(());
    }
    unsafe {
        libc::umask(0o077);
        libc::prctl(libc::PR_SET_DUMPABLE, 0, 0, 0, 0);
        libc::signal(libc::SIGTERM, stop as *const () as libc::sighandler_t);
        libc::signal(libc::SIGINT, stop as *const () as libc::sighandler_t);
    }
    let dir = runtime();
    if !dir.exists() {
        fs::DirBuilder::new().mode(0o700).create(&dir)?;
    }
    let m = fs::symlink_metadata(&dir)?;
    if !m.is_dir() || m.uid() != unsafe { libc::geteuid() } || m.mode() & 0o077 != 0 {
        return Err(io::ErrorKind::PermissionDenied.into());
    }
    let lock = fs::File::create(dir.join("engine.lock"))?;
    lock.try_lock().map_err(io::Error::from)?;
    let path = dir.join("control.sock");
    if path.exists() {
        fs::remove_file(&path)?;
    }
    let listener = UnixListener::bind(&path)?;
    listener.set_nonblocking(true)?;
    let mut tickets = transport::Tickets::default();
    // Restoration waits for the upstream outside the controller lock. Keep the
    // panel available to forget the saved profile while this is happening.
    let mut restore = controller::restore();
    while !EXIT.load(Ordering::Relaxed) {
        if let Some(child) = restore.as_mut() {
            if child.try_wait()?.is_some() {
                restore = None;
            }
        }
        match listener.accept() {
            Ok((stream, _)) => {
                let _ = serve(stream, &mut tickets);
            }
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
                tickets.expire();
                std::thread::sleep(Duration::from_millis(40))
            }
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(_) => break,
        }
    }
    drop(listener);
    let _ = fs::remove_file(path);
    if let Some(mut child) = restore {
        let _ = child.kill();
        let _ = child.wait();
    }
    controller::shutdown();
    Ok(())
}
