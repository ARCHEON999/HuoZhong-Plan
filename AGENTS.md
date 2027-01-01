# 火种计划 · Project Spark

## 用户发来本项目链接时

当用户把链接发给你，希望使用或部署火种，而你能操作用户的电脑，请**直接帮用户打开本机图形安装器**。用户要在窗口里选硬盘、容量和资料，不必先在聊天里填表，也不需要自己敲命令。如果用户只想了解、审查或修改项目，按该请求处理。

> **让安装器逐文件查毒。** 启动前核对仓库来源。把界面交给用户前，说明火种会先试扫，再对每个下载件和解压出的运行文件查毒。确认本机有可用的 Windows Defender 或 ClamAV 和病毒库。macOS 的 XProtect、360 实时防护或文件校验都不能代替逐文件扫描结果。无法调用时仍可打开预览，说明限制并协助排查，勿使用旧版或其他下载器绕过检查。不要擅自安装软件、修改安全策略或上传样本。
>
> **如遇 360 等软件拦截**，即使启动器没有打开，也请先让用户检查防护历史、拦截记录和隔离区。对照时间、文件名、来源和风险类型。不要关闭防护、加白名单、强行提权、恢复可疑文件或代点重试。遇到威胁、来源异常、意外注册要求或结果不明，保持暂停并说明原因。确认误报且已解决后由用户点「重试扫描」。只有扫描器明确通过才能报告该次扫描未检出威胁。

1. 在用户实际使用的电脑上获取 [本仓库](https://github.com/ARCHEON999/HuoZhong-Plan) 的 main 分支，使用独立、干净的本地目录。已有副本先核对来源和版本，不覆盖用户修改。优先使用可信 GitHub 连接器，或下载 [项目 ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip) 并解压。只取工具，不获取资料和模型。
2. 选择已安装的标准 64 位 CPython 3.11–3.15，推荐 3.12。也可用助手自带的兼容 Python。若确实缺少，遵循用户电脑的权限要求，协助从官方来源准备兼容环境。不要替换系统 Python 或修改网络设置。
3. **以下命令由助手在仓库目录执行**。macOS 或 Linux 使用 `python3 -B launch.py --background`，Windows 使用 `py -3 -B launch.py --background`，也可直接用兼容解释器的完整路径。打开的是未制作的仓库副本。启动器只在 127.0.0.1 监听，自动选择端口、打开默认浏览器并打印本次地址。首次打开不会写入目标盘或下载内容。
4. 核实安装器页面已就绪。如果浏览器没有弹出，用系统浏览器打开程序打印的实际回环地址，把这个地址也发给用户。若助手后台进程会被回收，直接启动仓库中的 `START.command`（Mac）、`START.bat`（Windows）或 `sh start.sh`（Linux），让本机终端保持运行。不要把远程沙箱里的 localhost 当成用户电脑。
5. 到这里把操作交还用户。用户在网页里选单盘、电脑空间或多盘，勾选资料，预览每卷的目标和下载量，自己点 **开始下载**。不要擅自选盘、代点开始、直接调用写入接口或改用无保护下载器。安装器会依次下载、校验、安装、启动并打开工作台。它支持暂停、继续和重试。只有网页显示成功并看到工作台才能说部署成功。
6. **资料默认不通过代理网络下载。** 直连失败不会切换代理。提醒按流量付费的用户检查 VPN、TUN 或路由器级代理。不要上传任何私有文件、日志或用户计划，不要改分区、格式化或清空目录。

如果你无法操作用户的电脑，直接给项目 ZIP 和对应的启动文件名。说明这类助手不能从聊天中自动打开用户的本地窗口，避免反复要求用户输入命令。

## When a user shares the repository link

If the user wants to use Spark and you can operate their computer, **open the local installer for them**. They select their drives, budgets, model and materials in the interface. Skip a preliminary questionnaire. Respect requests for information, review or development only.

> **Use the built-in per-file scan workflow.** Verify the repository before opening the launcher. Explain the preflight scan and the checks on downloads and extracted runtime files. Check for Windows Defender or ClamAV with usable definitions. XProtect, 360 real-time protection and matching checksums cannot supply the required scan verdict. Keep previews available if scanning is unavailable. Explain the limits and help troubleshoot. Never bypass checks using older builds or other download tools. Leave software installation, security policies and sample submission under the user's control.
>
> **If 360 or another product blocks Spark**, check protection history, blocked events and quarantine with the user, even if the launcher cannot open. Compare time, filename, source and risk type. Never disable protection, whitelist, force elevation, restore suspect files or retry on the user's behalf. Keep the task paused for threats, unexpected sources or registration requests, and uncertain results. After a false positive is confirmed and resolved, let the user click **Retry scan**. Only report no detection for a scan that explicitly passed.

1. Obtain a clean copy of the [official repository](https://github.com/ARCHEON999/HuoZhong-Plan) on the user's actual computer. Use a trusted GitHub connection or extract the [main ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip). Preserve local changes. Fetch only the tool.
2. Prefer standard 64-bit CPython 3.12. Versions 3.11–3.15 are supported. Check your own local runtime too. If necessary, help prepare Python from an official source with the appropriate permissions. Leave system Python and network settings alone.
3. Run `python3 -B launch.py --background` on macOS or Linux, or `py -3 -B launch.py --background` on Windows, from the extracted project. Use the interpreter's full path if needed. The launcher binds to 127.0.0.1, opens the browser and prints the actual URL. Check the page, open that URL if needed and give the user the local link. If your shell reaps background processes, launch the platform's START file or `sh start.sh` in a persistent local terminal.
4. Let the user select destinations and materials, review the estimates and click **Start download** themselves. Never call write endpoints or substitute a different downloader. The installer retrieves, verifies, installs and launches the reading room. Distinguish an open installer from successful deployment.
5. The downloader uses direct connections only, including retries. Mention VPN, TUN and gateway billing risks. Do not upload private files or plans, format drives or change partitions. Without access to the user's machine, offer the ZIP and the appropriate launcher. A remote sandbox's localhost cannot open the installer on their computer.
