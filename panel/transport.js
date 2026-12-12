// TweetNaCl is bundled inline. HTTP on a LAN may lack crypto.subtle, but must
// have getRandomValues. Never fall back to plaintext or to Math.random().
const wifiRPC = (() => {
  const endpoint = '/api/plugins/station-wifi.command/';
  const encode = bytes => btoa(String.fromCharCode(...bytes));
  const decode = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
  const unavailable = () => Object.assign(new Error('Нет защищённого ответа. Проверьте запуск службы и включение компонента «Команды Wi-Fi-репитера».'), {code:'transport_error'});
  async function http(path, init) {
    const response = await fetch(endpoint + path, init);
    if (!response.ok) throw Object.assign(unavailable(), {http:response.status});
    return response;
  }
  async function exchange(frame) {
    const marker = `WF1 ${frame.op} ${frame.client || frame.server} `;
    await http('invoke', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({args:[JSON.stringify(frame)]})});
    const until = Date.now() + (frame.op === 'hello' ? 10000 : 45000);
    let delay = 70;
    while (Date.now() < until) {
      await new Promise(resolve => setTimeout(resolve,delay));
      const log = await (await http('logs',{cache:'no-store'})).text();
      const result = log.split('\n').find(line => line.startsWith(marker));
      if (result) {
        const data = result.slice(marker.length);
        if (!data || data === '-') throw unavailable();
        return decode(data);
      }
      delay = Math.min(800,delay*2);
    }
    throw unavailable();
  }
  async function call(request) {
    if (!globalThis.crypto?.getRandomValues || !globalThis.nacl?.box) throw unavailable();
    const pair = nacl.box.keyPair();
    let plain, shared, opened;
    try {
      const pk = await exchange({op:'hello',client:encode(pair.publicKey)});
      if (pk.length !== 32) throw unavailable();
      shared = nacl.scalarMult(pair.secretKey,pk);
      if (!shared.some(Boolean)) throw unavailable();
      const nonce = nacl.randomBytes(24);
      plain = new TextEncoder().encode('WF1 request\n' + JSON.stringify(request));
      const ciphertext = nacl.box(plain,nonce,pk,pair.secretKey);
      plain.fill(0);
      const reply = await exchange({op:'box',server:encode(pk),nonce:encode(nonce),ciphertext:encode(ciphertext)});
      opened = nacl.box.open(reply.slice(24),reply.slice(0,24),pk,pair.secretKey);
      if (!opened) throw unavailable();
      const text = new TextDecoder().decode(opened), prefix = 'WF1 response\n';
      if (!text.startsWith(prefix)) throw unavailable();
      return JSON.parse(text.slice(prefix.length));
    } catch (error) {
      throw error?.code === 'transport_error' ? error : unavailable();
    } finally {
      pair.secretKey.fill(0); plain?.fill(0); shared?.fill(0); opened?.fill(0);
    }
  }
  // Luna cancels the previous invocation of the same plugin. Only one relay
  // invocation may be outstanding; never retry a mutation after a lost reply.
  let previous = Promise.resolve();
  return request => {
    const next = previous.then(() => call(request));
    previous = next.catch(() => {});
    return next;
  };
})();
