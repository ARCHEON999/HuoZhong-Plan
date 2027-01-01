# Project Spark · 火种计划

Set aside a drive or some space on your computer. Spark pairs a local AI model with an offline library that fits your storage and hardware. The lessons start with safe water and food supplies and build toward industrial production, so people can keep learning even if the internet disappears.

**Send this link to an AI assistant that can run commands on your computer.** It can open the installer for you. You choose what goes where and click **Start download**. You don't need to type any commands. Spark downloads over direct connections only.

```text
https://github.com/ARCHEON999/HuoZhong-Plan
```

[简体中文](README.md) · [Instructions for AI assistants](AGENTS.md) · [12 lessons from the ground up](guides/en.md) · [Collection catalog](catalog.json)

> **For desktop AI assistants** — Follow [AGENTS.md](AGENTS.md). Get a clean copy of the project and run `python3 -B launch.py --background` on macOS or Linux, or `py -3 -B launch.py --background` on Windows, on the user's computer. Check that the local installer opens. Before deployment, check local antivirus definitions, update if needed and verify. Leave drive selection and **Start download** to the user.

> **Spark scans each download locally.** It verifies the file, then requests a verdict from local antivirus software. A threat, quarantine or uncertain result triggers a **Security pause**. Only cleared files proceed to installation or use. You need a working Microsoft Defender or ClamAV scanner before downloading.

## From the link to your offline workspace

1. **Send the link.** If the assistant only describes the project, say “Open the Spark installer on my computer and wait for me to choose the drives.” If it cannot read the link, paste [the assistant instructions](https://raw.githubusercontent.com/ARCHEON999/HuoZhong-Plan/main/AGENTS.md) into the chat. The installer detects your operating system, RAM and free space. Opening it and previewing plans leave your destination drives untouched.
2. **Choose your storage and books.** Select one external drive, a folder on your computer or several drives. Set a budget in GB for each volume. Choose subjects or open **Choose individual archives** to search and select books. Spark recommends a model based on RAM and space on the first volume. Choose **Library only** to skip the model.
3. **Review the plan and start.** Click **Preview my plan**. Check the destination of each volume, estimated download size and any books that did not fit. Click **Start download**. Spark downloads and verifies the selected files, prepares the reader and any AI runtime, then opens the local workspace. Keep the computer awake and all destination drives connected. You can pause, resume or retry after a connection failure.
4. **Try it out.** Search for “Drinking water and hygiene”, then select a downloaded book and try a short keyword. If you installed a model, choose **Ask local AI**. Open the numbered references to check its answer. Spark flags answers without matching sources. When finished, use **Stop workspace and AI**, then **Quit installer** before ejecting the drives.

**Only have a web chat?** A link on its own cannot launch a program on your computer. [Download the ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip) and extract it. Double-click `START.command` on macOS or `START.bat` on Windows. On Linux, run `start.sh` from your file manager. The launchers need a compatible Python installation.

## If 360 or another antivirus blocks Spark

1. **Pause and keep protection on.** Check protection history, blocked events or quarantine. Match the time, filename, source and detection. A blocked launcher can prevent the installer page from opening. Ask your assistant to check the repository and the alert first.
2. **Avoid blanket exceptions.** Leave suspect files quarantined. Never whitelist a whole drive, disable protection or force a program to run as administrator. If uncertain, keep the task paused and consult the security vendor. After confirming and resolving a false positive, choose **Retry scan**. The installer rechecks existing files and may need to download missing files again.
3. **Check which scanner is available.** 360 can take over Windows protection, leaving Defender unavailable. Spark has no direct per-file integration with 360. Without a supported scanner, you can preview a plan, but downloading will pause before the first transfer.

## How automatic scanning works

- **Who updates the definitions?** Before deploying or resuming, your desktop AI checks the signature version and date. If definitions are missing or stale, the assistant uses the official updater within its permissions, checks the result and runs a test scan. Vendors maintain the definitions independently of Spark releases. The repository contains no signature database. Previews and offline reading skip updates.
- **If verification fails.** The assistant should explain the issue and pause deployment if it lacks permissions, connectivity or reliable status information. Vendor updaters use their own network settings and may incur proxy charges. When launched manually, the installer checks and scans files. You can ask your desktop AI to handle updates.
- **Before downloading.** Spark prefers Microsoft Defender on Windows. It also supports an existing [ClamAV](https://docs.clamav.net/) installation with working definitions on Windows, macOS and Linux. Apple's XProtect offers no supported per-file verdict for this workflow.
- **During setup.** Clicking **Start download** first tests the scanner with the public catalog file. Spark verifies and scans each runtime package, model and archive in sequence. Unapproved files remain temporary unless quarantined. The installer also scans each extracted runtime file in a private staging directory before installation. Resuming rechecks existing files. Command-line builds have the same safeguards.
- **On a security pause.** Read the filename, engine and message. Timeouts, missing permissions, unusable definitions and unknown scanner reports also stop the job. A pause alone does not establish infection. Leave temporary files unopened. Older installers lack these checks. Open a fresh copy of the current version.
- **Limits.** Scanning adds time and disk activity. For GGUF and ZIM files larger than 2,046 MiB, ClamAV scans overlapping windows of raw bytes. Allow at least 2 GiB of extra temporary space. This can miss patterns spanning windows or embedded content. Scanners can miss threats. A completed library works offline without a full rescan on every restart.

## Network costs and privacy

> **The installer must use direct connections for all downloads and retries.** Spark ignores system HTTP, HTTPS and SOCKS proxies and proxy environment variables. It never falls back to a proxy when a direct connection fails. It leaves your network settings unchanged.

- **If you pay for proxy traffic**, particularly in mainland China, try **Library only** and select a single small archive such as DevDocs Bash (about 0.57 MB). The first installation also downloads the reader. Check connection records and usage in your proxy client. Spark checks the route on each connection and redirect. It stops on common virtual interfaces, synthetic IP addresses or interfaces it cannot identify. On macOS it also binds each connection to the detected interface.
- **VPNs, TUN mode, transparent proxies and router-level proxies** can still intercept traffic outside the application. Your provider or a third party may charge for that traffic. Opening GitHub in a browser, downloading this repository and installing Python are outside Spark's control.
- **Your library stays local.** GitHub hosts tools, original guides and public download lists. Spark does not send files to online scanners or collect telemetry. Your antivirus software follows its own policies for cloud protection, sample submission, updates and network use. Keep personal files, drives and plans off GitHub. Remove private paths and account details before asking anyone for help.

## What you can do with Spark

The [12 lessons](guides/en.md) begin with safe water storage, literacy, measurement, farming and food reserves. Then explore technical drawing, materials, machines, electricity, repair and interchangeable parts. Each lesson includes a practical exercise, a way to check your work and titles to look up. Try asking the local AI to explain a passage in plain language, then compare its explanation with the original.

| Available storage | How Spark uses it |
| --- | --- |
| One external drive | One folder holds the model, workspace, guides and selected books. |
| Space on your computer | Enter the GB you can spare and choose an empty folder. Your existing file system stays in place. |
| Several drives or partitions | Plan up to 16 volumes of different sizes, each with its own label. Volume 1 holds the AI and launcher. Other volumes hold additional collections. Connect all drives during graphical setup and to search the entire library. |

Spark reserves 4% of each volume and another 1 GB on the first volume for software. It uses decimal GB and keeps each file intact. It never formats drives, changes partitions or creates a RAID array. Count shared free space only once. Keep separate backups of important material, since spreading files across drives provides no redundancy.

**Two sample plans** use all 10 subjects with Chinese-language sources preferred. The estimates include the model and collections. The software has its own allowance.

| Space available | Computer RAM | Automatic selection | Estimated space used |
| --- | --- | --- | --- |
| 512 GB | 16 GB | Qwen3-8B | 487.01 GB with 86 archives |
| 4 × 500 GB | 64 GB | Qwen3-32B | 214.69 / 221.25 / 220.35 / 215.14 GB with 90 archives |

The 90 [Kiwix](https://library.kiwix.org/) archives total about 851.67 GB. Choose from education, reference, water and shelter, health, agriculture, industry, science, computing, maps and the humanities. With limited space, select fewer subjects, use a smaller model or build a library without AI. Language preference affects priority. Archives retain their original language, and some are available in only one language.

## Use an existing library

- **Reopen Spark.** Use the same launcher inside the `Spark` folder on volume 1. A prepared drive opens the offline workspace directly. The launcher chooses an available port on `127.0.0.1`. Closing the browser tab leaves the service running. When using a standalone launcher, press Ctrl+C in its terminal and wait for it to exit before ejecting your drives.
- **Resume an interrupted installation.** Reopen the installer from the original project folder. Connect the destination drives and click **Refresh drives**. Select any custom folders again, choose **Restore this plan**, review the preview and start. Spark verifies and reuses completed files. Partial downloads resume when the source supports it. Choose a new folder if an existing one belongs to a different plan.
- **Find other volumes.** Spark looks for folders named `Spark` at common mount points and matches volumes from the same plan. Drive letters may change without affecting volume numbers. Restart the workspace after swapping drives. The advanced instructions below cover custom folders.
- **Read diagrams and watch videos.** The workspace extracts searchable text from the first 4 MiB of each entry. For the original layout, maps, videos or interactive pages, prepare a compatible [Kiwix reader](https://kiwix.org/en/applications/) separately. Search with keywords in the source language. For a Chinese collection, try a short Chinese term and ask the local AI for an explanation in English.
- **Rehearse offline.** Disconnect from the internet and restart Spark. Check search, references and model responses. AI can make mistakes and historical material can be outdated. For decisions involving health, drinking water, electrical systems, construction or other safety risks, check current authoritative guidance and consult qualified professionals. A library alone cannot guarantee that a community can rebuild.

## Requirements and sources

**Setup needs internet access. A prepared library works offline.** Run the graphical installer on the computer that will use Spark. The launcher looks for an existing Python installation. If needed, ask your assistant to set up standard 64-bit [CPython](https://www.python.org/downloads/) 3.11–3.15. We recommend 3.12.

Automatic runtime setup supports macOS 13 or later on Apple silicon and Intel, Windows x64, and Linux x64 with glibc 2.27 or later and the `ip` command. Ubuntu 24.04 or later is recommended for Linux. Use a file system that supports large files, such as exFAT, APFS or NTFS. Many archives exceed the FAT32 file size limit.

The installer uses a dedicated `Spark` folder at each destination. Volume 1 keeps the launchers, model and runtime packages. Before moving it to another computer, check operating system, architecture and Python compatibility.

[Models](models.json) come from Qwen's official repositories on ModelScope. The [reader and engine](runtimes.json) use libzim from PyPI and llama.cpp from GitHub. Models, runtime packages and some collections use pinned SHA-256 hashes. Other archives use their built-in ZIM checksums to detect transfer errors. Kiwix content comes directly from [Dotsrc](https://mirrors.dotsrc.org/kiwix/), [FAU](https://ftp.fau.de/kiwix/) and [Kiwix](https://download.kiwix.org/). Each source has its own licensing, attribution and regional terms. Download and use material only where permitted.

<details>
<summary>Advanced use · Command line and one drive at a time</summary>

1. [Download the project ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip), extract it and open a terminal in the folder containing `spark.py`. On Windows, replace `python3` with `py -3`.

2. Open the wizard. Select a storage layout, enter the available GB on each drive, check the operating system and RAM and choose subjects. You can start in the browser or continue manually. For manual setup, preview the plan, expand **Save a copy of the plan**, download `plan.json` to the project folder and quit the installer.

   ```sh
   python3 spark.py wizard
   ```

3. Check the direct connection. Replace the sample target below with a new folder on your mounted drive. Examples include `E:\Spark` on Windows, `/media/your-username/drive-name/Spark` on Linux and `./MySpark` for local storage. **Choose a folder below the drive root.** Review the destination and transfer size. Type `BUILD` to start.

   ```sh
   python3 spark.py probe
   python3 spark.py build plan.json --volume 1 --target "/Volumes/MyDrive/Spark"
   ```

4. For multiple volumes, use the same plan and change the volume number to 2, 3, 4 and so on. Set the matching destination each time. The command line lets you connect one drive at a time. Each volume gets a `CONTENTS.txt` and an `ARK_VOLUME_INFO.json`. If a transfer stops, rerun the same command. Verify each completed volume. Reading an entire large drive can take a while.

   ```sh
   python3 spark.py verify --target "/Volumes/MyDrive/Spark"
   ```

Run these commands from the prepared folder on volume 1. Repeat `--extra` to add more custom folders.

```sh
# Start the offline workspace
python3 spark.py serve
# Read without starting the AI model
python3 spark.py serve --reader-only
# Add a custom folder or missing volume
python3 spark.py serve --extra "/Volumes/Books/Library2"
```

- **Try one small archive.** Create a plan with `python3 spark.py plan example.json -o plan.json` using [example.json](example.json), or use your own plan. Find the volume containing `t4_devdocs_bash` in `plan.json`. Add `--only t4_devdocs_bash` to that volume's build command. This downloads just that archive, about 0.57 MB, and skips the model, reader and engine. Remove the option and rerun the command to build the rest of the volume.
- **Prepare on a different computer.** Add `--no-runtime` when building. While the destination computer is still online, run `python3 spark.py prepare` from volume 1 on that computer. It prepares the local reader and any required inference engine. That computer still needs Python.
- **Handle a runtime site timeout.** Run `python3 spark.py probe --data-only`. If both data sources pass, build with `--no-runtime` and run `python3 spark.py prepare` on volume 1 once the connection is available.
- **Recover from interrupted downloads or failed verification.** Keep the `.part` file and retry. If the source refuses to resume or a file is corrupt, move the affected file elsewhere and retry. A pinned version may disappear. Leave plan URLs and verification checks intact. After a catalog update, make a new plan to avoid mixing versions.
- **Adjust a plan.** Use actual free space and count shared capacity only once. The API and graphical installer use the same planner. See [AGENTS.md](AGENTS.md) for assistant setup and [example.json](example.json) for configuration.

</details>
