/**
 * ZIP, with nothing to install: writing one that is not compressed, and
 * reading one from anywhere. Only a slice of the file is in memory at a time,
 * and what a zip says of itself is never believed: the bytes that come out are
 * counted, so a small file that unpacks without end stops at the limit.
 *
 * Nothing here writes to a folder. A path in a zip is a name and no more.
 */

const TABLE = Uint32Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k += 1) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
export function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) c = TABLE[(c ^ bytes[i]) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

const LOCAL = 0x04034b50;
const ENTRY = 0x02014b50;
const END = 0x06054b50;
const MOST = 0xfffe;            // files, before a zip needs its newer form

const wrong = (words) => Object.assign(new Error(words), { zip: true });

/** `files` is [{ path, data }], data a string or bytes. Resolves a Blob. */
export function makeZip(files, when = new Date()) {
  if (files.length > MOST) throw wrong(`That is ${files.length.toLocaleString()} files, and one zip holds ${MOST.toLocaleString()}.`);
  const text = new TextEncoder();
  const year = Math.min(2107, Math.max(1980, when.getFullYear()));
  const day = ((year - 1980) << 9) | ((when.getMonth() + 1) << 5) | when.getDate();
  const time = (when.getHours() << 11) | (when.getMinutes() << 5) | (when.getSeconds() >> 1);
  const body = [];
  const list = [];
  let at = 0;
  let listed = 0;
  for (const { path, data } of files) {
    const name = text.encode(path);
    const bytes = typeof data === 'string' ? text.encode(data) : data;
    const crc = crc32(bytes);
    // The fields both headers share: version 2.0, names in UTF-8, stored.
    const fields = (view, i) => {
      [20, 0x0800, 0, time, day].forEach((v, k) => view.setUint16(i + k * 2, v, true));
      [crc, bytes.length, bytes.length].forEach((v, k) => view.setUint32(i + 10 + k * 4, v, true));
      view.setUint16(i + 22, name.length, true);
    };
    const head = new DataView(new ArrayBuffer(30));
    head.setUint32(0, LOCAL, true);
    fields(head, 4);
    const row = new DataView(new ArrayBuffer(46));
    row.setUint32(0, ENTRY, true);
    row.setUint16(4, 20, true);
    fields(row, 6);
    row.setUint32(42, at, true);
    body.push(head.buffer, name, bytes);
    list.push(row.buffer, name);
    at += 30 + name.length + bytes.length;
    listed += 46 + name.length;
  }
  if (at + listed > 0xfffffffe) throw wrong('That is more than 4 GB, and one zip cannot hold it.');
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, END, true);
  end.setUint16(8, files.length, true);
  end.setUint16(10, files.length, true);
  end.setUint32(12, listed, true);
  end.setUint32(16, at, true);
  return new Blob([...body, ...list, end.buffer], { type: 'application/zip' });
}

const view = async (blob, from, to) => new DataView(await blob.slice(from, to).arrayBuffer());

/** Most names say they are UTF-8. Some that are do not say so. */
function nameOf(bytes, utf8) {
  try { return new TextDecoder('utf-8', { fatal: !utf8 }).decode(bytes); } catch { return new TextDecoder('windows-1252').decode(bytes); }
}

/**
 * What is in a zip: [{ path, size, read(most) }]. `read` resolves the bytes,
 * and throws a sentence when they are damaged, locked, or more than `most`.
 * Folders are left out. Throws when it is no zip, or holds over `most` files.
 */
export async function readZip(blob, { most = 50000 } = {}) {
  const from = Math.max(0, blob.size - 65557);
  const tail = await view(blob, from, blob.size);
  let end = tail.byteLength - 22;
  while (end >= 0 && !(tail.getUint32(end, true) === END
    && end + 22 + tail.getUint16(end + 20, true) <= tail.byteLength)) end -= 1;
  if (end < 0) throw wrong('It is damaged, or it is not a zip.');
  const count = tail.getUint16(end + 10, true);
  const length = tail.getUint32(end + 12, true);
  const start = tail.getUint32(end + 16, true);
  if (count === 0xffff || length === 0xffffffff || start === 0xffffffff) {
    throw wrong('It is too large for one zip here. Unpack it and choose the folder.');
  }
  if (count > most) throw wrong(`It holds ${count.toLocaleString()} files, and ${most.toLocaleString()} is the most.`);
  // Some programs put something in front of a zip: the addresses are then short by that much.
  const list = from + end - length;
  const before = list - start;
  if (list < 0 || before < 0 || length > 64 * 1024 * 1024) throw wrong('It is damaged.');
  const dir = await view(blob, list, list + length);
  const out = [];
  for (let i = 0; i + 46 <= length && out.length < most && dir.getUint32(i, true) === ENTRY;) {
    const [flags, method] = [dir.getUint16(i + 8, true), dir.getUint16(i + 10, true)];
    const [crc, packed, size] = [16, 20, 24].map((k) => dir.getUint32(i + k, true));
    const [name, extra, note] = [28, 30, 32].map((k) => dir.getUint16(i + k, true));
    const at = before + dir.getUint32(i + 42, true);
    if (i + 46 + name > length) break;
    const path = nameOf(new Uint8Array(dir.buffer, i + 46, name), Boolean(flags & 0x0800));
    if (!/[\\/]$/.test(path)) out.push({ path, size, read: (limit) => unpack(blob, { flags, method, crc, packed, size, at }, limit) });
    i += 46 + name + extra + note;
  }
  return out;
}

async function unpack(blob, { flags, method, crc, packed, size, at }, limit) {
  if (flags & 1) throw wrong('it is locked with a password');
  if (method !== 0 && method !== 8) throw wrong('it is packed in a way this cannot read');
  if (size > limit) throw wrong('it is too large');
  const head = await view(blob, at, at + 30);
  if (head.byteLength < 30 || head.getUint32(0, true) !== LOCAL) throw wrong('it is damaged');
  const from = at + 30 + head.getUint16(26, true) + head.getUint16(28, true);
  const raw = blob.slice(from, from + packed);
  let bytes;
  if (!method) bytes = new Uint8Array(await raw.arrayBuffer());
  else {
    let stream;
    try { stream = new DecompressionStream('deflate-raw'); } catch {
      throw wrong('this browser cannot unpack it. Unpack the zip and choose the folder');
    }
    const parts = [];
    let n = 0;
    const reader = raw.stream().pipeThrough(stream).getReader();
    try {
      for (;;) {
        // eslint-disable-next-line no-await-in-loop
        const { done, value } = await reader.read();
        if (done) break;
        n += value.length;
        if (n > limit) throw wrong('it is too large');
        parts.push(value);
      }
    } catch (err) {
      reader.cancel().catch(() => {});
      throw err.zip ? err : wrong('it is damaged');
    }
    bytes = new Uint8Array(n);
    let to = 0;
    for (const p of parts) { bytes.set(p, to); to += p.length; }
  }
  if (bytes.length > limit) throw wrong('it is too large');
  if (crc32(bytes) !== crc) throw wrong('it is damaged');
  return bytes;
}
