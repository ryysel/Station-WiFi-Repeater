//! One ephemeral key pair per request. No long-term key files or replay cache.
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use crypto_box::{
    aead::{Aead, AeadCore, OsRng},
    PublicKey, SalsaBox, SecretKey,
};
use serde_json::Value;
use station_wifi_repeater::Frame;
use std::{
    collections::HashMap,
    time::{Duration, Instant},
};
use zeroize::Zeroizing;

#[derive(Default)]
pub struct Tickets(HashMap<String, (Instant, SalsaBox)>);

impl Tickets {
    pub fn expire(&mut self) {
        self.0
            .retain(|_, (born, _)| born.elapsed() < Duration::from_secs(30));
    }
    pub fn handle(
        &mut self,
        frame: Frame,
        dispatch: impl FnOnce(&[u8]) -> Value,
    ) -> Option<String> {
        self.expire();
        match frame {
            Frame::Hello { client } => {
                if self.0.len() >= 16 {
                    return None;
                }
                let peer = PublicKey::from_slice(&B64.decode(client).ok()?).ok()?;
                let private = SecretKey::generate(&mut OsRng);
                let id = B64.encode(private.public_key().as_bytes());
                self.0
                    .insert(id.clone(), (Instant::now(), SalsaBox::new(&peer, &private)));
                Some(id)
            }
            Frame::Box {
                server,
                nonce,
                ciphertext,
            } => {
                // Consume before authentication, parsing or any network action.
                let (_, channel) = self.0.remove(&server)?;
                let nonce: [u8; 24] = B64.decode(nonce).ok()?.try_into().ok()?;
                let body = Zeroizing::new(
                    channel
                        .decrypt(&nonce.into(), B64.decode(ciphertext).ok()?.as_slice())
                        .ok()?,
                );
                let request = body.strip_prefix(b"WF1 request\n")?;
                let result = dispatch(request);
                let mut reply = b"WF1 response\n".to_vec();
                serde_json::to_writer(&mut reply, &result).ok()?;
                let iv = SalsaBox::generate_nonce(&mut OsRng);
                let encrypted = channel.encrypt(&iv, reply.as_slice()).ok()?;
                Some(B64.encode([iv.as_slice(), &encrypted].concat()))
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn a_ticket_cannot_be_replayed_repaired_or_used_late() {
        let mut tickets = Tickets::default();
        let sk = SecretKey::generate(&mut OsRng);
        for case in ["valid", "tampered", "expired"] {
            let server = tickets
                .handle(
                    Frame::Hello {
                        client: B64.encode(sk.public_key().as_bytes()),
                    },
                    |_| unreachable!(),
                )
                .unwrap();
            let peer = PublicKey::from_slice(&B64.decode(&server).unwrap()).unwrap();
            let channel = SalsaBox::new(&peer, &sk);
            let nonce = SalsaBox::generate_nonce(&mut OsRng);
            let sealed = channel
                .encrypt(&nonce, &b"WF1 request\nstatus"[..])
                .unwrap();
            let msg = |mut data: Vec<u8>, flip| {
                if flip {
                    data[0] ^= 1;
                }
                Frame::Box {
                    server: server.clone(),
                    nonce: B64.encode(nonce),
                    ciphertext: B64.encode(data),
                }
            };
            if case == "expired" {
                tickets.0.get_mut(&server).unwrap().0 -= Duration::from_secs(31);
            }
            let answer = tickets.handle(msg(sealed.clone(), case == "tampered"), |r| {
                assert_eq!(case, "valid");
                assert_eq!(r, b"status");
                Value::Bool(true)
            });
            assert_eq!(answer.is_some(), case == "valid");
            assert!(tickets
                .handle(msg(sealed, false), |_| unreachable!())
                .is_none());
        }
    }
}
