using System.Buffers.Binary;
using System.Globalization;
using System.Security.Cryptography;

// Some modern Apple linkers preserve N_ARM_THUMB_DEF in the symbol table but
// clear bit zero on the final pointers. dyld calls initializers and LC_MAIN
// through those addresses, so a halfword-aligned entry can fault before main.
internal static class ArmThumbPointers
{
    public static void Restore(string file, string rebases)
    {
        byte[] data = File.ReadAllBytes(file);
        uint Word(int offset) => BinaryPrimitives.ReadUInt32LittleEndian(data.AsSpan(offset));
        const uint Mach32 = 0xfeedface, CpuArm = 12, Executable = 2;
        if (Word(0) != Mach32 || Word(4) != CpuArm || Word(12) != Executable)
            throw new InvalidDataException("Expected an unsigned, thin ARM executable.");

        const uint Segment = 1, Symtab = 2, Uuid = 0x1b, Main = 0x80000028, CodeSignature = 0x1d;
        int symtab = 0, entries = 0, main = 0, uuid = 0, command = 28;
        uint imageBase = 0, dataBase = 0, dataSize = 0, dataFile = 0;
        for (uint i = 0; i < Word(16); i++)
        {
            switch (Word(command))
            {
                case Segment:
                    if (data.AsSpan(command + 8, 7).SequenceEqual("__TEXT\0"u8))
                        imageBase = Word(command + 24);
                    if (data.AsSpan(command + 8, 7).SequenceEqual("__DATA\0"u8))
                    {
                        dataBase = Word(command + 24);
                        dataFile = Word(command + 32);
                        dataSize = Word(command + 36);
                    }
                    break;
                case Symtab:
                    symtab = checked((int)Word(command + 8));
                    entries = checked((int)Word(command + 12));
                    break;
                case Main: main = command + 8; break;
                case Uuid: uuid = command + 8; break;
                case CodeSignature: throw new InvalidDataException("Thumb fixups must precede signing.");
            }
            command = checked(command + (int)Word(command + 4));
        }
        if (main == 0 || Word(main + 4) != 0 || dataSize < 4 || symtab == 0 || entries == 0)
            throw new InvalidDataException("Missing ARM entry point, data segment or symbols.");

        // Use only defined, non-debug section symbols with a Thumb descriptor.
        HashSet<uint> thumb = [];
        for (int i = 0, n = symtab; i < entries; i++, n += 12)
            if ((data[n + 4] & 0xee) == 0x0e && (data[n + 6] & 8) != 0)
                thumb.Add(Word(n + 8) & ~1u);
        if (thumb.Count == 0)
            throw new InvalidDataException("Missing ARM Thumb definitions.");

        int changed = 0, pointers = 0;
        void RestoreAt(int offset, uint target)
        {
            if ((target & 1) == 0 && thumb.Contains(target))
            {
                data[offset] |= 1;
                changed++;
            }
        }
        RestoreAt(main, checked(imageBase + Word(main)));

        // LLVM decodes dyld's actual pointer locations. Never scan arbitrary
        // integers, PC-relative instructions, imported binds or unwind records.
        foreach (ReadOnlySpan<char> line in rebases.AsSpan().EnumerateLines())
        {
            if (!line.StartsWith("__DATA ", StringComparison.Ordinal) || !line.TrimEnd().EndsWith("pointer", StringComparison.Ordinal))
                continue;
            int start = line.IndexOf("0x", StringComparison.Ordinal);
            int end = line.LastIndexOf("pointer", StringComparison.Ordinal);
            if (start < 0 || end <= start + 2 ||
                !uint.TryParse(line[(start + 2)..end].Trim(), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out uint address) ||
                address < dataBase || address - dataBase > dataSize - 4)
                throw new InvalidDataException("Unexpected ARM rebase record: " + line.ToString());
            int offset = checked((int)(dataFile + (address - dataBase)));
            RestoreAt(offset, Word(offset));
            pointers++;
        }
        if (pointers == 0)
            throw new InvalidDataException("Missing ARM dyld rebases.");
        if (changed == 0) return;
        // Preserve a deterministic UUID distinct from an unfixed linked image.
        if (uuid != 0)
        {
            var id = data.AsSpan(uuid, 16);
            id.Clear();
            SHA256.HashData(data).AsSpan(0, 16).CopyTo(id);
            id[6] = (byte)((id[6] & 15) | 0x50);
            id[8] = (byte)((id[8] & 63) | 0x80);
        }
        File.WriteAllBytes(file, data);
        Console.WriteLine($"Restored {changed} ARM Thumb entry and function pointer tags.");
    }
}
