//! Wire format shared by the resident service and the one-shot Luna relay.
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

pub const MAX_FRAME: u64 = 2048;

pub fn runtime() -> PathBuf {
    #[cfg(debug_assertions)]
    if let Some(dir) = std::env::var_os("WIFI_TEST_RUN") {
        return dir.into();
    }
    PathBuf::from("/run/station-wifi-repeater")
}

// Only these public fields are ever accepted on the command line. In particular,
// never deserialize a Wi-Fi configuration here, or log an inbound frame on error.
#[derive(Serialize, Deserialize)]
#[serde(tag = "op", rename_all = "lowercase", deny_unknown_fields)]
pub enum Frame {
    Hello {
        client: String,
    },
    Box {
        server: String,
        nonce: String,
        ciphertext: String,
    },
}
