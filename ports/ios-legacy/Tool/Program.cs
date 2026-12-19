using System.Diagnostics;
using System.Globalization;
using System.IO.Compression;
using System.Text.RegularExpressions;
using System.Xml.Linq;

try
{
    new Publisher(args.Single()).Build();
    return 0;
}
catch (Exception ex)
{
    Console.Error.WriteLine("iOS Legacy: " + ex.Message);
    return 1;
}

sealed class Publisher
{
    readonly ILookup<string, string> inputs;
    readonly string root, entry, name, scratch, sdk;
    readonly string? linkRoot = Environment.GetEnvironmentVariable("IOSLEGACY_LINK_ROOT");
    string Get(string key, string fallback = "") => inputs[key].FirstOrDefault() ?? fallback;
    bool Flag(string key) => bool.TryParse(Get(key), out bool value) && value;
    static string Full(string path) => Path.GetFullPath(path);
    static string Dir(string path) => Directory.CreateDirectory(path).FullName;

    public Publisher(string spec)
    {
        inputs = File.ReadAllLines(spec).Where(line => line.Contains('=')).Select(line => line.Split('=', 2))
            .Where(parts => parts[1].Length > 0).ToLookup(parts => parts[0], parts => parts[1]);
        root = Path.GetFullPath("..", AppContext.BaseDirectory);
        sdk = Environment.GetEnvironmentVariable("IOSLEGACY_SDK_PATH") ?? Path.Combine(root, "iPhoneOS9.3.sdk");
        if (linkRoot != null)
        {
            if (!File.Exists(Path.Combine(linkRoot, "imports.json")))
                throw new Exception("Missing iOS Legacy link-only files. Run the SDK installer again.");
            Console.WriteLine("iOS Legacy link-only mode (precompiled 9.3 objects and verified imports)");
        }
        else if (!File.Exists(Path.Combine(sdk, "SDKSettings.json")) ||
            Run("plutil", "-extract", "CanonicalName", "raw", Path.Combine(sdk, "SDKSettings.plist")).Trim() != "iphoneos9.3")
            throw new Exception("Activate iOS Legacy with the prepared iPhoneOS9.3.sdk device sysroot.");
        entry = Full(Get("Entry"));
        name = Path.GetFileNameWithoutExtension(entry);
        scratch = Dir(Path.Combine(Path.GetDirectoryName(Full(spec))!, "ioslegacy"));
    }

    static string Run(string tool, params string[] arguments)
    {
        var info = new ProcessStartInfo(tool) { RedirectStandardOutput = true };
        foreach (string arg in arguments)
            info.ArgumentList.Add(arg);
        using var process = Process.Start(info)!;
        string output = process.StandardOutput.ReadToEnd();
        process.WaitForExit();
        if (process.ExitCode != 0)
            throw new Exception($"{tool} failed ({process.ExitCode}) {output}");
        return output;
    }

    string Compile(string arch)
    {
        string cpu = arch == "arm" ? "armv7" : "arm64";
        string dir = Dir(Path.Combine(scratch, arch));
        string native = Path.Combine(root, "runtime", arch);
        string obj = Path.Combine(dir, "managed.o");
        var refs = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (string path in inputs["Reference"].Concat(Directory.GetFiles(Path.Combine(root, "runtime/framework"), "*.dll"))
                     .Concat(Directory.GetFiles(native, "*.dll")))
            refs[Path.GetFileName(path)] = path;
        refs.Remove(Path.GetFileName(entry));
        List<string> ilc = [entry, "-o:" + obj, "--targetos:ios", "--targetarch:" + arch,
            "--macho-minimum-os-version:7.0", "--noinlinetls", "-O", "--stacktracedata:frames",
            "--scanreflection", "--runtimeknob:RUNTIME_IDENTIFIER=ioslegacy-" + arch,
            "--generateunmanagedentrypoints:System.Private.CoreLib,HIDDEN"];
        if (!Flag("NoDSymUtil")) ilc.Add("-g");
        ilc.AddRange(refs.Values.Select(p => "-r:" + p));
        foreach (string assembly in new[] { "CoreLib", "TypeLoader", "Reflection.Execution", "StackTraceMetadata" })
            ilc.Add("--initassembly:System.Private." + assembly);
        foreach (string library in new[] { "__Internal", "System.Native", "libSystem.Native",
            "System.IO.Compression.Native", "libSystem.IO.Compression.Native",
            "libSystem.Security.Cryptography.Native.Apple!AppleCryptoNative_GetRandomBytes" }.Concat(inputs["PInvoke"]).Distinct())
            ilc.Add("--directpinvoke:" + library);
        foreach (string method in new[] { "Create", "Update", "Final", "Reset", "Clone", "OneShot", "Free", "Current" })
            ilc.Add("--directpinvoke:libSystem.Security.Cryptography.Native.Apple!AppleCryptoNative_Digest" + method);
        foreach (string feature in new[] {
            "System.Globalization.Invariant=true", "System.Globalization.Hybrid=false",
            "System.Globalization.PredefinedCulturesOnly=true", "System.Diagnostics.Debugger.IsSupported=false",
            "System.Diagnostics.Tracing.EventSource.IsSupported=false", "System.Reflection.Metadata.MetadataUpdater.IsSupported=false",
            "System.Runtime.CompilerServices.RuntimeFeature.IsDynamicCodeSupported=false",
            "System.Runtime.InteropServices.BuiltInComInterop.IsSupported=false",
            "System.ComponentModel.TypeDescriptor.IsComObjectDescriptorSupported=false",
            "System.Resources.ResourceManager.AllowCustomResourceTypes=false", "System.Threading.Thread.EnableAutoreleasePool=false",
            "System.StartupHookProvider.IsSupported=false", "System.Text.Json.JsonSerializer.IsReflectionEnabledByDefault=false",
            "System.Net.Quic.IsSupported=false", "System.Net.Http.SocketsHttpHandler.Http3Support=false" })
        {
            ilc.Add("--feature:" + feature);
            ilc.Add("--runtimeknob:" + feature);
        }
        string rsp = Path.Combine(dir, "ilc.rsp");
        File.WriteAllLines(rsp, ilc.Select(x => "\"" + x + "\""));
        Console.WriteLine($"NativeAOT iOS Legacy {cpu} · {name}");
        Console.Write(Run("dotnet", Path.Combine(root, "runtime/ilc/ilc.dll"), "@" + rsp));

        string[] common = ["clang", "-target", cpu + "-apple-ios7.0", "-isysroot", sdk];
        // Hosted CI has Xcode's linker but no historical headers or sysroot.
        // Limit that mode to libraries actually imported by 9.3 reference builds.
        string? contract = linkRoot == null ? null : Path.Combine(linkRoot, cpu);
        List<string> link = contract == null
            ? [.. common, "-Wl,-dead_strip", "-Wl,-no_adhoc_codesign", obj]
            : ["ld", "-arch", cpu, "-platform_version", "ios", "7.0", "9.3", "-Z",
               "-L" + contract, "-F" + contract, "-dead_strip", "-no_adhoc_codesign", obj];
        if (arch == "arm")
            link.AddRange(contract == null
                ? ["-Wl,-no_compact_unwind", "-Wl,-segprot,__AOT,rx,rx"]
                : ["-no_compact_unwind", "-segprot", "__AOT", "rx", "rx"]);
        int index = 0;
        foreach (string source in inputs["Source"])
        {
            string[] settings = source.Split('|');
            bool arc = settings[0].EndsWith(".m") && !string.Equals(settings.ElementAtOrDefault(1), "false", StringComparison.OrdinalIgnoreCase);
            if (contract != null)
            {
                string hash = Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(settings[0])));
                string prebuilt = Path.Combine(contract, hash + (arc ? ".arc.o" : ".o"));
                if (!File.Exists(prebuilt))
                    throw new Exception($"No matching 9.3 object for {settings[0]}. Install with --sysroot to compile native sources.");
                link.Add(prebuilt);
                continue;
            }
            string output = Path.Combine(dir, $"native{index++}.o");
            List<string> compile = [.. common, "-O2", "-fPIC", "-fblocks", "-Werror=unguarded-availability",
                "-DNATIVEAOT_IOSLEGACY=1", "-I", Path.Combine(root, "lib/net11.0")];
            if (arc)
                compile.Add("-fobjc-arc");
            Run("xcrun", [.. compile, "-c", settings[0], "-o", output]);
            link.Add(output);
        }
        link.AddRange(inputs["Library"]);
        link.AddRange(Directory.GetFiles(native, "*.o"));
        link.AddRange(Directory.GetFiles(native, "*.a"));
        link.AddRange(["-lc++", "-liconv", "-lz", "-lobjc"]);
        foreach (string framework in new[] { "UIKit", "Foundation", "CoreFoundation", "CoreGraphics", "Security" }
                     .Concat(inputs["Framework"]).Distinct())
            link.AddRange(["-framework", framework]);
        if (contract != null)
        {
            string resources = Run("xcrun", "clang", "-print-resource-dir").Trim();
            link.AddRange(["-lSystem", Path.Combine(resources, "lib/darwin/libclang_rt.ios.a")]);
        }
        string binary = Path.Combine(dir, name);
        Run("xcrun", [.. link, "-o", binary]);
        if (arch == "arm")
            ArmThumbPointers.Restore(binary, Run("xcrun", "llvm-objdump", "--macho", "--rebase", binary));
        string commands = Run("xcrun", "otool", "-l", binary);
        if (Run("xcrun", "lipo", "-archs", binary).Trim() != cpu ||
            !Regex.IsMatch(commands, @"LC_VERSION_MIN_IPHONEOS\s+cmdsize \d+\s+version 7\.0\s+sdk 9\.3\b") ||
            commands.Contains("sectname __thread") || (arch == "arm" && !commands.Contains("sectname __aot_eh_frame")))
            throw new Exception($"Invalid architecture, version, TLS or unwind sections in {binary}");
        return binary;
    }

    void Manifest(string path)
    {
        var plist = Get("Manifest") == "" ? new XDocument(new XElement("plist", new XAttribute("version", "1.0"), new XElement("dict")))
            : XDocument.Parse(Run("plutil", "-convert", "xml1", "-o", "-", Get("Manifest")));
        plist.DocumentType?.Remove();
        var dict = plist.Root!.Element("dict")!;
        void Set(string key, XElement value, bool replace = true)
        {
            XElement? previous = dict.Elements("key").FirstOrDefault(k => k.Value == key);
            if (previous == null) dict.Add(new XElement("key", key), value);
            else if (replace) previous.ElementsAfterSelf().First().ReplaceWith(value);
        }
        void Text(string key, string text, bool replace = true) => Set(key, new XElement("string", text), replace);
        Text("CFBundlePackageType", "APPL");
        Text("CFBundleExecutable", name);
        Text("CFBundleIdentifier", Get("Id", "org.example." + name.Replace('_', '-')), Get("Id") != "");
        Text("CFBundleName", name, false);
        Text("CFBundleDisplayName", Get("Title", name), Get("Title") != "");
        Text("CFBundleShortVersionString", Get("Version", "1.0"), Get("Version") != "");
        Text("CFBundleVersion", Get("Build", "1"), Get("Build") != "");
        Text("CFBundleInfoDictionaryVersion", "6.0");
        Text("MinimumOSVersion", "7.0");
        Text("DTPlatformName", "iphoneos");
        Text("DTSDKName", "iphoneos9.3");
        Set("LSRequiresIPhoneOS", new XElement("true"));
        Set("CFBundleSupportedPlatforms", new XElement("array", new XElement("string", "iPhoneOS")));
        Set("UIDeviceFamily", new XElement("array", new XElement("integer", 1), new XElement("integer", 2)), false);
        string icon = Get("Icon");
        if (icon.Length > 0)
        {
            if (!Regex.IsMatch(icon, "^[a-zA-Z0-9_]+$"))
                throw new Exception("Invalid app icon name");
            XElement Files(params int[] sizes) => new("array", sizes.Select(n => new XElement("string", $"{icon}_{n}")));
            XElement Primary(params int[] sizes) => new("dict", new XElement("key", "CFBundlePrimaryIcon"),
                new XElement("dict", new XElement("key", "CFBundleIconFiles"), Files(sizes)));
            Set("CFBundleIconFiles", Files(57, 60));
            Set("CFBundleIcons", Primary(57, 60));
            Set("CFBundleIcons~ipad", Primary(57, 60, 72, 76, 83));
        }
        plist.Save(path);
        Run("plutil", "-lint", path);
    }

    void Sign(string app)
    {
        if (!Flag("Sign")) return;
        string identity = Get("Key");
        if (identity == "" || (identity != "-" && Get("Profile") == ""))
            throw new Exception("Specify CodesignKey and a CodesignProvision file, or set EnableCodeSigning=false.");
        if (Get("Profile") != "")
            File.Copy(Get("Profile"), Path.Combine(app, "embedded.mobileprovision"));
        List<string> args = ["--force", "--sign", identity, "--digest-algorithm=sha1,sha256", "--timestamp=none"];
        if (Get("Entitlements") != "")
            args.AddRange(["--entitlements", Get("Entitlements")]);
        Run("codesign", [.. args, app]);
        Run("codesign", "--verify", "--strict", app);
    }

    static void CopyTree(string source, string destination)
    {
        Dir(destination);
        foreach (var path in Directory.EnumerateFiles(source, "*", SearchOption.AllDirectories))
        {
            var target = Path.Combine(destination, Path.GetRelativePath(source, path));
            Dir(Path.GetDirectoryName(target)!);
            File.Copy(path, target);
        }
    }

    static void InstallBundle(string source, string dest, string executable, string manifest = "Info.plist")
    {
        if (Directory.Exists(dest) && (!File.Exists(Path.Combine(dest, executable)) ||
            !File.Exists(Path.Combine(dest, manifest))))
            throw new Exception("Refusing to replace unrecognized directory " + dest);
        // Keep the replacement on the destination volume, even with a custom -o.
        string transaction = Dir(dest + ".tmp-" + Guid.NewGuid().ToString("N"));
        string next = Path.Combine(transaction, "next");
        string previous = Path.Combine(transaction, "previous");
        try
        {
            CopyTree(source, next);
            if (Directory.Exists(dest)) Directory.Move(dest, previous);
            try { Directory.Move(next, dest); }
            catch
            {
                if (Directory.Exists(previous)) Directory.Move(previous, dest);
                throw;
            }
        }
        finally
        {
            // Preserve the backup if even the rollback failed.
            if (!Directory.Exists(previous) || File.Exists(Path.Combine(dest, executable)))
                Directory.Delete(transaction, true);
        }
    }

    string ArchiveDirectory()
    {
        if (Get("ArchiveDir") != "") return Full(Get("ArchiveDir"));
        var now = DateTime.Now;
        string root = Get("ArchiveBase", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
            "Library", "Developer", "Xcode", "Archives"));
        string folder = Path.Combine(root, now.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture));
        string prefix = Get("Project", name) + " " + now.ToString("M-dd-yy h.mm tt", CultureInfo.InvariantCulture);
        for (int i = 1; ; i++)
        {
            string path = Path.Combine(folder, prefix + (i == 1 ? "" : " " + i) + ".xcarchive");
            if (!Path.Exists(path)) return Full(path);
        }
    }

    public void Build()
    {
        var arches = Get("Rid") switch {
            "ioslegacy-arm" => new[] { "arm" },
            "ioslegacy-arm64" => ["arm64"],
            "ioslegacy-universal" => ["arm", "arm64"],
            _ => throw new Exception("Unsupported device RID.")
        };
        string[] slices = arches.Select(Compile).ToArray();
        string stage = Dir(Path.Combine(scratch, "stage-" + Guid.NewGuid().ToString("N")));
        try
        {
            string dest = Path.TrimEndingDirectorySeparator(Full(Get("App")));
            string package = Path.Combine(stage, "package");
            string app = Dir(Path.Combine(package, "Payload", Path.GetFileName(dest)));
            string binary = Path.Combine(app, name);
            if (slices.Length == 1) File.Copy(slices[0], binary);
            else Run("xcrun", ["lipo", "-create", ..slices, "-output", binary]);
            Manifest(Path.Combine(app, "Info.plist"));
            foreach (string item in inputs["Resource"].Distinct())
            {
                var pair = item.Split('|', 2);
                string target = Path.GetFullPath(pair[1] == "" ? Path.GetFileName(pair[0]) : pair[1], app);
                if (!target.StartsWith(app + "/", StringComparison.Ordinal) || target.Contains("/_CodeSignature/") ||
                    Path.GetFileName(target) == "embedded.mobileprovision")
                    throw new Exception("Invalid bundle resource " + target);
                Dir(Path.GetDirectoryName(target)!);
                File.Copy(pair[0], target);
            }
            string symbols = dest + ".dSYM";
            if (!Flag("NoDSymUtil"))
            {
                // Keep debugging information outside Payload, even for an unsigned package.
                string dsym = Path.Combine(stage, Path.GetFileName(symbols));
                Run("xcrun", "dsymutil", binary, "-o", dsym);
                string dwarf = Path.Combine("Contents", "Resources", "DWARF", name);
                InstallBundle(dsym, symbols, dwarf, "Contents/Info.plist");
                if (Get("PublishSymbols") != "")
                {
                    string copy = Path.Combine(Dir(Get("PublishSymbols")), Path.GetFileName(symbols));
                    if (copy != symbols) InstallBundle(dsym, copy, dwarf, "Contents/Info.plist");
                }
            }
            Sign(app);
            InstallBundle(app, dest, name);
            Console.WriteLine("App bundle -> " + dest);
            if (Flag("Archive"))
            {
                string archive = ArchiveDirectory();
                string appName = Path.GetFileName(dest);
                InstallBundle(app, Path.Combine(archive, "Products", "Applications", appName), name);
                if (!Flag("NoDSymUtil"))
                    InstallBundle(symbols, Path.Combine(archive, "dSYMs", Path.GetFileName(symbols)),
                        Path.Combine("Contents", "Resources", "DWARF", name), "Contents/Info.plist");
                var manifest = XDocument.Load(Path.Combine(app, "Info.plist")).Root!.Element("dict")!;
                var properties = new XElement("dict", new XElement("key", "ApplicationPath"),
                    new XElement("string", "Applications/" + appName), new XElement("key", "Architectures"),
                    new XElement("array", arches.Select(cpu => new XElement("string", cpu == "arm" ? "armv7" : cpu))));
                foreach (string key in new[] { "CFBundleIdentifier", "CFBundleVersion", "CFBundleShortVersionString" })
                    properties.Add(new XElement("key", key), manifest.Elements("key").Single(k => k.Value == key).ElementsAfterSelf().First());
                new XDocument(new XElement("plist", new XAttribute("version", "1.0"), new XElement("dict",
                    new XElement("key", "ArchiveVersion"), new XElement("integer", 2),
                    new XElement("key", "Name"), new XElement("string", name),
                    new XElement("key", "SchemeName"), new XElement("string", name),
                    new XElement("key", "CreationDate"), new XElement("date", DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ")),
                    new XElement("key", "ApplicationProperties"), properties))).Save(Path.Combine(archive, "Info.plist"));
                File.WriteAllText(Path.Combine(scratch, "archive-path.txt"), archive);
                Console.WriteLine("Archive -> " + archive);
            }
            if (Flag("Ipa"))
            {
                string ipa = Full(Get("Package"));
                Dir(Path.GetDirectoryName(ipa)!);
                string temporary = Path.Combine(scratch, Guid.NewGuid().ToString("N") + ".ipa");
                ZipFile.CreateFromDirectory(package, temporary, CompressionLevel.Fastest, false);
                File.Move(temporary, ipa, true);
                Console.WriteLine("IPA -> " + ipa);
            }
        }
        finally { Directory.Delete(stage, true); }
    }
}
