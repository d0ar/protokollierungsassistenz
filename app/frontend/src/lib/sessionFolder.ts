/**
 * Session folders of the recording software (requirement 46).
 *
 * The software stores a meeting as one WMA file per minute and channel:
 * <folder>/<YYYY_MM_DD>/<HH>/C001/<id>_<nn>_<id>_<YYYY>_<MM>_<DD>_<HHMM>_d.wma, next to
 * encrypted project and marker files. Only the minute files are sent; the backend joins
 * them. Blocks are runs of minutes without a gap; the person can leave blocks out.
 */

export interface FolderFile {
  file: File;
  /** path inside the chosen folder, e.g. "Sitzung/2026_12_14/18/C001/…_1800_d.wma" */
  path: string;
}

export interface FolderMinute {
  start: Date;
  /** one file per channel */
  files: FolderFile[];
}

export interface FolderBlock {
  key: string;
  start: Date;
  minutes: FolderMinute[];
}

export interface SessionFolder {
  name: string;
  blocks: FolderBlock[];
  /** most channels of one minute (C001, C002 …) */
  channels: number;
}

const MINUTE_NAME = /_(\d{4})_(\d{2})_(\d{2})_(\d{2})(\d{2})_d\.wma$/i;
const MINUTE_MS = 60_000;

/** Start of the minute from the file name, null for any other file. */
export function minuteStart(name: string): Date | null {
  const m = MINUTE_NAME.exec(name.split(/[\\/]/).pop() ?? '');
  if (!m) return null;
  const [year, month, day, hour, minute] = m.slice(1).map(Number) as [number, number, number, number, number];
  const d = new Date(year, month - 1, day, hour, minute);
  return d.getMonth() === month - 1 && d.getDate() === day ? d : null;
}

/** The minute files of a chosen folder in time order and grouped into blocks; null without any. */
export function readFolder(files: FolderFile[]): SessionFolder | null {
  const byStart = new Map<number, FolderMinute>();
  for (const f of files) {
    const start = minuteStart(f.path);
    if (!start) continue;
    const minute = byStart.get(start.getTime()) ?? { start, files: [] };
    minute.files.push(f);
    byStart.set(start.getTime(), minute);
  }
  if (byStart.size === 0) return null;
  const minutes = [...byStart.values()].sort((a, b) => a.start.getTime() - b.start.getTime());
  const blocks: FolderBlock[] = [];
  let previous: FolderMinute | null = null;
  for (const minute of minutes) {
    if (!previous || minute.start.getTime() - previous.start.getTime() !== MINUTE_MS) {
      blocks.push({ key: String(minute.start.getTime()), start: minute.start, minutes: [] });
    }
    blocks[blocks.length - 1]!.minutes.push(minute);
    previous = minute;
  }
  const name = files[0]?.path.split(/[\\/]/)[0] ?? '';
  return { name, blocks, channels: Math.max(...minutes.map((m) => m.files.length)) };
}

/** Blocks chosen at first: all except those of a single minute (usually a test recording). */
export function defaultBlocks(folder: SessionFolder): Set<string> {
  return new Set(folder.blocks.filter((b) => b.minutes.length > 1).map((b) => b.key));
}

/** The files to upload for the chosen blocks, in time order. */
export function chosenFiles(folder: SessionFolder, chosen: Set<string>): FolderFile[] {
  return folder.blocks.filter((b) => chosen.has(b.key)).flatMap((b) => b.minutes.flatMap((m) => m.files));
}

export function chosenMinutes(folder: SessionFolder, chosen: Set<string>): number {
  return folder.blocks.filter((b) => chosen.has(b.key)).reduce((n, b) => n + b.minutes.length, 0);
}

const dayFmt = new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
const timeFmt = new Intl.DateTimeFormat('de-DE', { hour: '2-digit', minute: '2-digit' });

/** "14.12.2026 17:26, 1 Min" or "14.12.2026 18:00–20:57, 177 Min" */
export function blockLabel(block: FolderBlock): string {
  const n = block.minutes.length;
  const start = `${dayFmt.format(block.start)} ${timeFmt.format(block.start)}`;
  if (n === 1) return `${start}, 1 Min`;
  const end = new Date(block.start.getTime() + n * MINUTE_MS);
  return `${start}–${timeFmt.format(end)}, ${n} Min`;
}

/** "14.12. 18:42" for a minute the backend replaced by silence (ISO local time). */
export function minuteLabel(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : `${dayFmt.format(d).slice(0, 6)} ${timeFmt.format(d)}`;
}

// ----- reading a dropped folder (File and Directory Entries API) -----

interface Entry {
  isFile: boolean;
  isDirectory: boolean;
  name: string;
  fullPath: string;
}
interface FileEntry extends Entry {
  file(success: (f: File) => void, failure?: (e: unknown) => void): void;
}
interface DirectoryEntry extends Entry {
  createReader(): { readEntries(success: (entries: Entry[]) => void, failure?: (e: unknown) => void): void };
}

async function walk(entry: Entry, out: FolderFile[]): Promise<void> {
  if (entry.isFile) {
    const file = await new Promise<File>((resolve, reject) => (entry as FileEntry).file(resolve, reject));
    out.push({ file, path: entry.fullPath.replace(/^\//, '') });
    return;
  }
  if (!entry.isDirectory) return;
  const reader = (entry as DirectoryEntry).createReader();
  // readEntries returns the entries in batches (Chrome: 100) until an empty one
  for (;;) {
    const batch = await new Promise<Entry[]>((resolve, reject) => reader.readEntries(resolve, reject));
    if (batch.length === 0) break;
    for (const child of batch) await walk(child, out);
  }
}

/** All files of a dropped folder with their paths; null if no folder was dropped. */
export async function droppedFolder(items: DataTransferItemList | { webkitGetAsEntry(): Entry | null }[]): Promise<FolderFile[] | null> {
  const entries = Array.from(items as ArrayLike<{ webkitGetAsEntry?: () => unknown }>)
    .map((item) => (item.webkitGetAsEntry?.() ?? null) as Entry | null)
    .filter((e): e is Entry => !!e);
  if (!entries.some((e) => e.isDirectory)) return null;
  const out: FolderFile[] = [];
  for (const entry of entries) await walk(entry, out);
  return out;
}

/** The files of an <input webkitdirectory> with their paths. */
export function pickedFolder(files: FileList | File[]): FolderFile[] {
  return Array.from(files).map((file) => ({ file, path: file.webkitRelativePath || file.name }));
}
