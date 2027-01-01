# 火种计划 · Project Spark

## 用户发来本项目链接时

当用户把链接发给你，希望使用或部署火种，而你能操作用户的电脑，请**直接帮用户打开本机图形安装器**。用户要在窗口里选硬盘、容量和资料，不必先在聊天里填表，也不需要自己敲命令。如果用户只想了解、审查或修改项目，按该请求处理。

> **让安装器逐文件查毒。** 启动前核对仓库来源。把界面交给用户前，说明火种会先试扫，再对每个下载件和解压出的运行文件查毒。确认本机有可用的 Windows Defender 或 ClamAV 和病毒库。macOS 的 XProtect、360 实时防护或文件校验都不能代替逐文件扫描结果。无法调用时仍可打开预览，说明限制并协助排查，勿使用旧版或其他下载器绕过检查。不要擅自安装软件、修改安全策略或上传样本。
>
> **如遇 360 等软件拦截**，即使启动器没有打开，也请先让用户检查防护历史、拦截记录和隔离区。对照时间、文件名、来源和风险类型。不要关闭防护、加白名单、强行提权、恢复可疑文件或代点重试。遇到威胁、来源异常、意外注册要求或结果不明，保持暂停并说明原因。确认误报且已解决后由用户点「重试扫描」。只有扫描器明确通过才能报告该次扫描未检出威胁。

### 病毒库由用户电脑上的 AI 按需维护

每次新部署或恢复下载前，由你检查实际使用的杀毒软件。根据本机报告决定是否更新，无需等待 GitHub 发布新版本，也不用让用户输入命令。仅预览、明确要求不下载或打开已完成的离线工作台时，不联网更新。

1. **读取当前状态。** 查看引擎是否启用、病毒库版本、最后更新时间和过期提示。状态正常就复用。遇到缺库或过期，用该引擎的官方更新工具处理。若只是目录错误或无读取权限，先查清原因。遇到威胁或隔离告警，按照上面的拦截流程处理。
2. **按本机环境选择操作。** Windows Defender 用 PowerShell 的 `Get-MpComputerStatus` 查看 `AMRunningMode`、`AntivirusEnabled`、`AntivirusSignatureVersion`、`AntivirusSignatureLastUpdated` 和 `DefenderSignaturesOutOfDate`。需要更新时用 `Update-MpSignature -ErrorAction Stop`。如果由 360 等其他产品接管，保留现有防护设置，不要强制切换。ClamAV 用已安装的 `clamscan --version` 核对病毒库版本和日期，必要时用同套官方 `freshclam` 更新。确认更新位置与火种调用的扫描器默认读取位置一致。不要把病毒库放进仓库、资料盘或共享包。
3. **复查并试扫。** 再读一次状态，确认病毒库可用且无过期告警。字段缺失或只有引擎版本时，不要声称病毒库已更新。用启动器所用的兼容 Python 在项目目录运行 `python3 -B spark.py check-av`（Windows 可用 `py -3 -B spark.py check-av`）。它只试扫公开目录文件。退出码为 0 且 JSON 中 `scan_passed` 为 `true` 表示试扫通过。向用户简述扫描器、病毒库时间、是否更新及试扫结果，之后由用户点「开始下载」或「重试扫描」。
4. **遵守本机权限和网络限制。** 更新工具有独立的网络策略，不受火种下载器的直连设置保护。留意计费代理，勿擅自改路由。遇到权限不足、断网、引擎缺失或更新失败时，说明原因，保留预览并暂停部署。不要为更新创建常驻任务，不要跳过查毒。

### 打开安装器

1. 在用户实际使用的电脑上获取 [本仓库](https://github.com/ARCHEON999/HuoZhong-Plan) 的 main 分支，使用独立、干净的本地目录。已有副本先核对来源和版本，不覆盖用户修改。优先使用可信 GitHub 连接器，或下载 [项目 ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip) 并解压。只取工具，不获取资料和模型。
2. 选择已安装的标准 64 位 CPython 3.11–3.15，推荐 3.12。也可用助手自带的兼容 Python。若确实缺少，遵循用户电脑的权限要求，协助从官方来源准备兼容环境。不要替换系统 Python 或修改网络设置。
3. **以下命令由助手在仓库目录执行**。macOS 或 Linux 使用 `python3 -B launch.py --background`，Windows 使用 `py -3 -B launch.py --background`，也可直接用兼容解释器的完整路径。打开的是未制作的仓库副本。启动器只在 127.0.0.1 监听，自动选择端口、打开默认浏览器并打印本次地址。首次打开不会写入目标盘或下载内容。
4. 核实安装器页面已就绪。如果浏览器没有弹出，用系统浏览器打开程序打印的实际回环地址，把这个地址也发给用户。若助手后台进程会被回收，直接启动仓库中的 `START.command`（Mac）、`START.bat`（Windows）或 `sh start.sh`（Linux），让本机终端保持运行。不要把远程沙箱里的 localhost 当成用户电脑。
5. 如果用户要实际部署，按上面的病毒库流程检查、按需更新并试扫，再把操作交还用户。用户在网页里选单盘、电脑空间或多盘，勾选资料，预览每卷的目标和下载量，自己点 **开始下载**。不要擅自选盘、代点开始、直接调用写入接口或改用无保护下载器。安装器会依次下载、校验、安装、启动并打开工作台。它支持暂停、继续和重试。只有网页显示成功并看到工作台才能说部署成功。
6. **资料默认不通过代理网络下载。** 直连失败不会切换代理。提醒按流量付费的用户检查 VPN、TUN 或路由器级代理。不要上传任何私有文件、日志或用户计划，不要改分区、格式化或清空目录。

如果你无法操作用户的电脑，直接给项目 ZIP 和对应的启动文件名。说明这类助手不能从聊天中自动打开用户的本地窗口，避免反复要求用户输入命令。

## When a user shares the repository link

If the user wants to use Spark and you can operate their computer, **open the local installer for them**. They select their drives, budgets, model and materials in the interface. Skip a preliminary questionnaire. Respect requests for information, review or development only.

> **Use the built-in per-file scan workflow.** Verify the repository before opening the launcher. Explain the preflight scan and the checks on downloads and extracted runtime files. Check for Windows Defender or ClamAV with usable definitions. XProtect, 360 real-time protection and matching checksums cannot supply the required scan verdict. Keep previews available if scanning is unavailable. Explain the limits and help troubleshoot. Never bypass checks using older builds or other download tools. Leave software installation, security policies and sample submission under the user's control.
>
> **If 360 or another product blocks Spark**, check protection history, blocked events and quarantine with the user, even if the launcher cannot open. Compare time, filename, source and risk type. Never disable protection, whitelist, force elevation, restore suspect files or retry on the user's behalf. Keep the task paused for threats, unexpected sources or registration requests, and uncertain results. After a false positive is confirmed and resolved, let the user click **Retry scan**. Only report no detection for a scan that explicitly passed.

### Maintain definitions on the user's computer

Before a new deployment or a resumed download, check the scanner that Spark will actually use. Handle any needed updates locally without waiting for a GitHub release or asking the user to type commands. Skip online updates for previews, no-download requests and offline use of a completed library.

1. **Read the status.** Check engine availability, signature version, update date and expiration warnings. Reuse current definitions. If missing or stale, use the vendor's official updater. Investigate incorrect paths and access errors first. Treat threats or quarantine as security events.
2. **Use the local provider.** For Defender, use PowerShell `Get-MpComputerStatus` to check `AMRunningMode`, `AntivirusEnabled`, `AntivirusSignatureVersion`, `AntivirusSignatureLastUpdated` and `DefenderSignaturesOutOfDate`. Run `Update-MpSignature -ErrorAction Stop` when needed. Preserve the active provider if 360 or another product manages protection. For ClamAV, inspect `clamscan --version` for the signature version and date, then use the matching official `freshclam` if needed. Verify that the updater writes to the database location Spark's scanner reads by default. Keep definitions out of the repository, target drives and shared archives.
3. **Recheck and test.** Read the status again and confirm the database is usable without expiration warnings. Missing fields or an engine version alone cannot establish freshness. Run `python3 -B spark.py check-av` or `py -3 -B spark.py check-av` on Windows in the repository using the launcher's compatible interpreter. This tests only the public catalog. Exit code 0 and JSON `scan_passed` set to `true` indicate a successful test. Report the scanner, definition date, any update and the test result. Leave **Start download** or **Retry scan** to the user.
4. **Respect local permissions and network policy.** Antivirus updaters follow their own network policies outside Spark's direct downloader. Watch for metered proxies. Leave routes unchanged. If permissions, connectivity, a missing scanner or an update failure prevent verification, explain the problem, keep previews available and pause deployment. Never create scheduled tasks or skip scanning.

### Open the installer

1. Obtain a clean copy of the [official repository](https://github.com/ARCHEON999/HuoZhong-Plan) on the user's actual computer. Use a trusted GitHub connection or extract the [main ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip). Preserve local changes. Fetch only the tool.
2. Prefer standard 64-bit CPython 3.12. Versions 3.11–3.15 are supported. Check your own local runtime too. If necessary, help prepare Python from an official source with the appropriate permissions. Leave system Python and network settings alone.
3. Run `python3 -B launch.py --background` on macOS or Linux, or `py -3 -B launch.py --background` on Windows, from the extracted project. Use the interpreter's full path if needed. The launcher binds to 127.0.0.1, opens the browser and prints the actual URL. Check the page, open that URL if needed and give the user the local link. If your shell reaps background processes, launch the platform's START file or `sh start.sh` in a persistent local terminal.
4. For deployment, complete the definition checks, any needed update and test above. Let the user select destinations and materials, review the estimates and click **Start download** themselves. Never call write endpoints or substitute a different downloader. The installer retrieves, verifies, installs and launches the reading room. Distinguish an open installer from successful deployment.
5. The downloader uses direct connections only, including retries. Mention VPN, TUN and gateway billing risks. Do not upload private files or plans, format drives or change partitions. Without access to the user's machine, offer the ZIP and the appropriate launcher. A remote sandbox's localhost cannot open the installer on their computer.
