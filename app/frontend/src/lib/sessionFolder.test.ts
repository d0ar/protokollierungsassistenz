import { describe, expect, it } from 'vitest';
import {
  blockLabel,
  chosenFiles,
  chosenMinutes,
  defaultBlocks,
  droppedFolder,
  minuteLabel,
  minuteStart,
  pickedFolder,
  readFolder,
  type FolderFile,
} from './sessionFolder';

const P = '638700000000000000_01_12345678';
const f = (path: string): FolderFile => ({ file: new File(['x'], path.split('/').pop()!), path });
const minute = (hhmm: string, channel = 'C001') =>
  f(`Ausschuss 20261214/2026_12_14/${hhmm.slice(0, 2)}/${channel}/${P}_2026_12_14_${hhmm}_d.wma`);

/** the session of 14.12.2026: one test minute, then 18:00–20:56 */
function meeting(): FolderFile[] {
  const out = [minute('1726'), f(`Ausschuss 20261214/Ausschuss 14.12.2026.spax`), f(`Ausschuss 20261214/2026_12_14/18/C001/${P}_2026_12_14_1800.lev`)];
  for (let h = 18; h <= 20; h++) for (let m = 0; m < (h === 20 ? 57 : 60); m++) out.push(minute(`${h}${String(m).padStart(2, '0')}`));
  return out;
}

describe('session folders (requirement 46)', () => {
  it('reads the minute from the file name, ignores other files', () => {
    expect(minuteStart(`a/b/${P}_2026_12_14_1800_d.wma`)).toEqual(new Date(2026, 11, 14, 18, 0));
    expect(minuteStart(`a\\b\\${P}_2026_12_14_1859_d.WMA`)).toEqual(new Date(2026, 11, 14, 18, 59));
    expect(minuteStart(`${P}_2026_12_14_1800.lev`)).toBeNull();
    expect(minuteStart(`${P}_2026_02_30_1800_d.wma`)).toBeNull(); // no 30 February
  });

  it('finds the blocks of the meeting and leaves out the test minute', () => {
    const folder = readFolder(meeting())!;
    expect(folder.name).toBe('Ausschuss 20261214');
    expect(folder.channels).toBe(1);
    expect(folder.blocks.map(blockLabel)).toEqual(['14.12.2026 17:26, 1 Min', '14.12.2026 18:00–20:57, 177 Min']);
    const chosen = defaultBlocks(folder);
    expect(chosenMinutes(folder, chosen)).toBe(177);
    const files = chosenFiles(folder, chosen);
    expect(files).toHaveLength(177);
    expect(files[0]!.path).toMatch(/_1800_d\.wma$/);
    expect(files[176]!.path).toMatch(/_2056_d\.wma$/);
  });

  it('keeps the channels of a minute together and counts them', () => {
    const folder = readFolder([minute('1801', 'C002'), minute('1800', 'C001'), minute('1800', 'C002'), minute('1801', 'C001')])!;
    expect(folder.channels).toBe(2);
    expect(folder.blocks).toHaveLength(1);
    expect(chosenFiles(folder, defaultBlocks(folder)).map((x) => x.path.split('/')[3])).toEqual(['C001', 'C002', 'C002', 'C001']);
  });

  it('a folder without minute files is not a session folder', () => {
    expect(readFolder([f('Fotos/bild.jpg')])).toBeNull();
  });

  it('names a silenced minute', () => {
    expect(minuteLabel('2026-12-14T18:42')).toBe('14.12. 18:42');
  });

  it('reads a dropped folder in batches and keeps the paths', async () => {
    const file = (name: string, dir: string) => ({
      isFile: true, isDirectory: false, name, fullPath: `/${dir}/${name}`,
      file: (ok: (f: File) => void) => ok(new File(['x'], name)),
    });
    const dir = (name: string, children: unknown[], batch = 2) => {
      let i = 0;
      return {
        isFile: false, isDirectory: true, name, fullPath: `/${name}`,
        createReader: () => ({ readEntries: (ok: (e: unknown[]) => void) => ok(children.slice(i, (i += batch))) }),
      };
    };
    const names = ['a_2026_12_14_1800_d.wma', 'a_2026_12_14_1801_d.wma', 'a_2026_12_14_1802_d.wma', 'x.lev'];
    const root = dir('Sitzung', names.map((n) => file(n, 'Sitzung')));
    const files = await droppedFolder([{ webkitGetAsEntry: () => root as never }]);
    expect(files!.map((x) => x.path)).toEqual(names.map((n) => `Sitzung/${n}`));
    expect(await droppedFolder([{ webkitGetAsEntry: () => file('a.mp3', 'x') as never }])).toBeNull();
  });

  it('takes the paths of a picked folder', () => {
    const picked = new File(['x'], 'a_2026_12_14_1800_d.wma');
    Object.defineProperty(picked, 'webkitRelativePath', { value: 'Sitzung/2026_12_14/18/C001/a_2026_12_14_1800_d.wma' });
    expect(pickedFolder([picked])[0]!.path).toBe('Sitzung/2026_12_14/18/C001/a_2026_12_14_1800_d.wma');
  });
});
