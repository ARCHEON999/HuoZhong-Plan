# Project Spark · 火种计划

[简体中文](README.md) · [Instructions for AI assistants](AGENTS.md) · [12 lessons from the ground up](guides/en.md) · [Collection catalog](catalog.json)

**For AI assistants** — Ask the user in their own language, “How much space can you set aside for Spark? Will you use one external drive, a folder on your computer, or several drives or partitions? If you have more than one, how many GB are available on each?” Skip questions the user has already answered. Follow [AGENTS.md](AGENTS.md) to learn about their computer and interests. Show the plan and wait for confirmation before downloading.

Set aside a drive or some space on your computer. Project Spark helps you build an offline AI assistant and a local library for learning how to rebuild civilization from scratch, from basic survival skills to industrial production.

**To get started, send this link to an AI assistant that can read web pages.**

```text
https://github.com/ARCHEON999/HuoZhong-Plan
```

If the assistant just summarizes the page, add “Follow AGENTS.md in this repository to help me build Project Spark. Ask how much storage I have first.” If it cannot open the link, paste [the instructions](https://raw.githubusercontent.com/ARCHEON999/HuoZhong-Plan/main/AGENTS.md) into the chat. Only an assistant with access to your computer can run commands for you.

## Network costs and privacy

> **Spark’s downloader uses direct connections only.** It ignores system HTTP, HTTPS and SOCKS proxies and proxy environment variables. If a direct connection fails, the downloader stops. You can leave an ordinary system proxy enabled. Spark does not change your proxy settings.

- **If you pay for proxy traffic**, particularly in mainland China, run `python3 spark.py probe` first. Check connection records and usage in your proxy client, then try a small download. The downloader checks the route on each connection and redirect. It stops if it detects a common virtual interface, a synthetic IP address or an interface it cannot identify. On macOS it also binds the connection to the detected interface.
- **TUN mode, VPNs, transparent proxies and router-level proxies** can still intercept traffic outside the application. Your provider or a third party may charge for that traffic. Opening GitHub in a browser, downloading this repository and installing Python are outside the downloader’s control.
- GitHub hosts the tools, original guides and public download lists. You download the books and models directly from their sources. Spark needs no cloud storage account. It uploads no personal files and sends no telemetry. **Keep your drive contents, private files and personal plan off GitHub.** Folder names, drive letters and questions stay on your computer. Anything you send to another AI service is subject to that service’s privacy policy.

## What you can do with Spark

Start with the [12 lessons](guides/en.md). Learn about safe water storage, literacy, measurement, farming and food reserves. Then explore technical drawing, materials, machines, electricity, repair and interchangeable parts. Each lesson includes an exercise, a way to check your work and titles to look up. Try searching for “Drinking water and hygiene”, ask the local AI to explain it in plain language, then open the numbered references under the answer to check the source.

| Available storage | How Spark uses it |
| --- | --- |
| One external drive | One folder holds the model, local workspace, guides and selected books. |
| Space on your computer | Enter the GB you can spare and choose an empty folder. Your existing file system stays in place. |
| Several drives or partitions | Plan up to 16 volumes of different sizes, each with its own label. Volume 1 holds the AI and launcher. The other volumes hold additional collections. Build them one at a time and connect them together to search across them. |

Spark reserves 4% of each volume and another 1 GB on the first volume for the runtime. It uses decimal GB and keeps each file intact. It never formats drives, changes partitions or creates a RAID array. Keep separate backups of important material. Spreading files across drives provides extra capacity without redundancy.

**Two sample plans** use all 10 subjects with Chinese-language sources preferred. The estimates include the model and collections. The runtime has its own allowance.

| Space available | Computer RAM | Automatic selection | Estimated space used |
| --- | --- | --- | --- |
| 512 GB | 16 GB | Qwen3-8B | 487.01 GB with 86 collections |
| 4 × 500 GB | 64 GB | Qwen3-32B | 214.69 / 221.25 / 220.35 / 215.14 GB with 90 collections |

The 90 [Kiwix](https://library.kiwix.org/) archives total about 851.67 GB. Choose from education, reference, water and shelter, health, agriculture, industry, science, computing, maps and the humanities. With limited space, select fewer subjects, use a smaller model or build a library without AI. The language preference affects priority. Archives retain their original language, and some are available in only one language.

## Build your library

**You need internet access for setup. Once prepared, the library works offline.** If possible, build it on the computer where you will use it.

Install standard 64-bit [CPython](https://www.python.org/downloads/) 3.11–3.15. We recommend 3.12. Automatic runtime setup supports macOS 13 or later on Apple silicon and Intel, Windows x64, and Linux x64 with glibc 2.27 or later and the `ip` command. For Linux, Ubuntu 24.04 or later is recommended. Use a file system that supports large files, such as exFAT, APFS or NTFS. Many archives exceed the FAT32 file size limit.

1. [Download the project ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip), extract it and open a terminal in the folder containing `spark.py`. On Windows, you can replace `python3` with `py -3`.

2. Run the following command to open the local wizard in your browser. Choose a storage layout, enter the available GB on each drive, select the operating system, enter the computer’s **RAM** and choose subjects. Review each volume and any omitted items. Save `plan.json` in the project folder, then press Ctrl+C in the terminal to close the wizard. This step only creates a plan.

   ```sh
   python3 spark.py wizard
   ```

3. Check the direct connection first. Replace the sample target with a new folder on your drive. Examples include `E:\Spark` on Windows, `/media/your-username/drive-name/Spark` on Linux and `./MySpark` for local storage. Make sure the drive is mounted. **Choose a folder below the drive root.** Check the destination and download size shown in the terminal. Type `BUILD` to start.

   ```sh
   python3 spark.py probe
   python3 spark.py build plan.json --volume 1 --target "/Volumes/MyDrive/Spark"
   ```

4. For multiple volumes, use the same plan and change the volume number to 2, 3, 4 and so on. Set the matching destination each time. You can connect one drive at a time. Each volume gets a `CONTENTS.txt` and an `ARK_VOLUME_INFO.json`. If a transfer stops, rerun the same command. Downloads resume where the source supports it. Verify each volume when complete. Reading an entire large drive can take a while.

   ```sh
   python3 spark.py verify --target "/Volumes/MyDrive/Spark"
   ```

## Use Spark offline

Open the Spark folder on volume 1. Double-click `START.command` on macOS or `START.bat` on Windows. On Linux run `sh start.sh`. Alternatively, run the first command below from that folder. The workspace listens only on your computer at [127.0.0.1:18088](http://127.0.0.1:18088/) by default. Closing the browser leaves the service running. **Press Ctrl+C in the launch window**, wait for the process to exit, then eject the drive through your operating system.

```sh
python3 spark.py serve
# Read without starting the AI model
python3 spark.py serve --reader-only
# Add a custom folder or a missing volume. Repeat --extra for more volumes.
python3 spark.py serve --extra "/Volumes/Books/Library2"
```

Spark looks for folders named `Spark` at common mount points and matches volumes from the same plan. Drive letters can change without affecting volume numbers. Search all connected volumes together and check which ones are missing. Restart the workspace after swapping drives.

Use keywords in the source language. For a Chinese collection, try a short Chinese term and ask the local AI to explain the results in English. The workspace extracts searchable text from the first 4 MiB of each entry. To view original diagrams, maps, videos or interactive pages, prepare a compatible [Kiwix reader](https://kiwix.org/en/applications/) separately.

**Test before going offline.** Restart the workspace, search for “Drinking water and hygiene”, then select a downloaded book and search for a short term. Choose **Ask local AI** and open the references to verify the answer. If there are no matches, the answer is marked as having no sources.

AI can make mistakes and historical material can be outdated. For decisions involving health, drinking water, electrical systems, construction or other safety risks, check current authoritative standards and consult qualified professionals. Rebuilding civilization is the project’s aim. A library alone cannot guarantee that outcome.

## Common questions

- **Can I try a small download first?** Create a plan from [example.json](example.json) or use your own. Find the volume containing `t4_devdocs_bash` in `plan.json`. Add `--only t4_devdocs_bash` to the build command for that volume. This downloads just that archive, about 0.57 MB, and skips the model and engine. Remove the option and rerun the command to build the rest of the volume.
- **What if I build on a different computer?** Add `--no-runtime` when building. While the destination computer is still online, run `python3 spark.py prepare` from volume 1 on that computer. It prepares the local reader and any required inference engine. The destination computer still needs Python.
- **Only the runtime site times out?** Run `python3 spark.py probe --data-only`. If both data sources pass, build with `--no-runtime` and run `python3 spark.py prepare` on volume one when the connection is available.
- **What if a direct download stops or verification fails?** Keep the `.part` file and retry. If the source refuses to resume or a file is corrupt, move the affected file elsewhere and retry. A pinned version may disappear from its source. Leave plan URLs and verification checks intact. After a catalog update, make a new plan to avoid mixing versions.
- **What if the archives are too large or downloads are too slow?** Replan using actual free space. Count shared space on the same disk only once. The API and wizard use the same algorithm. To plan in a terminal, run `python3 spark.py plan example.json -o plan.json`. See [AGENTS.md](AGENTS.md) for configuration options.
- **Where do the files come from?** [Models](models.json) come from Qwen’s official repositories on ModelScope. The [reader and engine](runtimes.json) use libzim from PyPI and llama.cpp from GitHub. The models, engine and some collections use pinned SHA-256 hashes. Other archives use their built-in ZIM checksums to detect transfer errors. Kiwix content comes directly from [Dotsrc](https://mirrors.dotsrc.org/kiwix/), [FAU](https://ftp.fau.de/kiwix/) and [Kiwix](https://download.kiwix.org/). Each source has its own licensing, attribution and regional terms. Download and use material only where permitted.
