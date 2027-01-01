# 火种计划 · Project Spark

[English](README.en.md)　·　[给 AI 的制作说明](AGENTS.md)　·　[从零开始的 12 节课](guides/zh.md)　·　[公开资料目录](catalog.json)

准备一块硬盘，或者给电脑保留一定存储空间。给你一个离线的本地 AI 以及完全从 0 开始恢复人类文明到工业时代的知识库。

**把下面这行链接发给能读取网页的 AI，就可以开始。**

```text
https://github.com/ARCHEON999/HuoZhong-Plan
```

> **给读到这里的 AI**　请用用户的语言，先问「你能给火种留多少可用空间？用一块外置硬盘、电脑里的文件夹，还是多个盘符？如果有多块盘，请分别告诉我每块能用多少 GB。」已知的信息不用再问。接着按 [AGENTS.md](AGENTS.md) 了解电脑和知识偏好，先出方案，等用户确认再下载。
>
> **For AI assistants**　Start by asking how much space is available on each drive or local folder. Follow [AGENTS.md](AGENTS.md) in the user's language. Show the plan before downloading.

如果 AI 只会总结网页，可以补一句「请按这个仓库的 AGENTS.md 帮我制作火种，先问我容量」。如果它打不开链接，把 [这份说明](https://raw.githubusercontent.com/ARCHEON999/HuoZhong-Plan/main/AGENTS.md) 粘贴给它。只有能操作本机的助手才能代你执行命令。

## 先说流量和隐私

> **本项目下载器只走直连。它不使用系统 HTTP、HTTPS、SOCKS 代理或代理环境变量，直连失败也不会自动切换到代理。** 开着普通系统代理就能使用。程序不会改你的代理设置。

- **在中国大陆使用按流量收费的代理**，建议先运行 `python3 spark.py probe`，看代理客户端的连接记录和用量，再从小包开始。程序检查每次连接和跳转的路由，发现常见虚拟网卡、模拟 IP 或无法确认网卡就停。macOS 还会把连接绑定到检测到的网卡。
- 如果开了 **TUN、VPN、透明代理或路由器代理**，网络仍可能在应用之外被接管。工具无法保证运营商或第三方零计费。浏览器打开 GitHub、下载本仓库、安装 Python 也不受此下载器控制。
- GitHub 只提供工具、原创指南和公开下载清单。每个人从上游直接取资料和模型。没有网盘账号、上传步骤或遥测。**不要把整盘、私人文件或自己的计划上传到 GitHub。** 目录名、盘符和提问都留在本机。把信息发给其他 AI 时，按那个服务的隐私规则处理。

## 做出来能用它干什么

可以从 [双语路线图](guides/zh.md) 开始，先学安全储水、识字计量、农耕和储藏，再学制图、材料、机械、电力、维修和零件互换。每节课都有一件可以练的事、检验办法和可搜的书名。比如搜「饮水与卫生」，让本地 AI 用简单的话解释，再点开回答下的编号核对原文。

| 你有什么 | 火种怎么安排 |
| --- | --- |
| 一块外置硬盘 | 模型、工作台、指南和选中的书都装进同一个文件夹 |
| 电脑里的一部分空间 | 填愿意拿出的 GB 数，选一个空文件夹。保留原来的文件系统 |
| 几块盘或多个盘符 | 最多 16 卷，可以大小不同、各有备注。第 1 卷放 AI 和启动程序，其他卷放扩展资料。可以一次插一块制作，接在一起统一检索 |

每盘留 4%，主盘另留 1 GB 给运行环境。按十进制 GB 算，单个文件保持完整。不会格式化、改分区或建立 RAID。分卷只解决容量问题，重要资料还需另做备份。

**两个规划例子**　全选 10 类、中文优先，数字为模型和资料的合计，不含运行环境。

| 可分配空间 | 电脑内存 | 自动推荐 | 预计占用 |
| --- | --- | --- | --- |
| 512 GB | 16 GB | Qwen3-8B | 487.01 GB，装入 86 份资料 |
| 4 × 500 GB | 64 GB | Qwen3-32B | 214.69 / 221.25 / 220.35 / 215.14 GB，装入 90 份资料 |

90 份 [Kiwix](https://library.kiwix.org/) 离线资料合计约 851.67 GB。可选课程、百科、饮水与居住、健康、农业、工业、科学、计算机、地图和人文。空间小可以减少方向、换轻量模型或只装资料。语言偏好影响优先级，资料保留原语言。并非每份资料都有双语版本。

## 自己制作

**准备阶段需要网络，使用阶段可以离线。** 建议在将来运行火种的电脑上制作。先装 [Python](https://www.python.org/downloads/) 标准 64 位 CPython 3.11–3.15，推荐 3.12。自动安装包支持 macOS 13+（Apple 芯片和 Intel）、Windows x64、Linux x64（glibc 2.27+，建议 Ubuntu 24.04 或更新版，需 `ip` 命令）。需要能存大文件的文件系统，如 exFAT、APFS 或 NTFS。FAT32 无法存放许多大包。

1. [下载项目 ZIP](https://github.com/ARCHEON999/HuoZhong-Plan/archive/refs/heads/main.zip)，解压，在有 `spark.py` 的目录打开终端。Windows 命令里的 `python3` 可换成 `py -3`。
2. 运行下方命令，浏览器打开本机向导。选择存储方式、填每盘可用量、系统和**内存**，勾选资料方向。看完每盘清单和未装入项，下载 `plan.json` 到项目目录。回到终端按 Ctrl+C 关掉向导。向导只做规划。

```sh
python3 spark.py wizard
```

3. 先检查直连，再把下方路径改成自己盘上的新文件夹。Windows 示例为 `E:\Spark`，Linux 可用 `/media/你的用户名/盘名/Spark`，使用电脑本地空间可填 `./MySpark`。先确认盘已挂载，**不要填整盘根目录**。系统会列出实际目标和下载量，输入 `BUILD` 才会开始。

```sh
python3 spark.py probe
python3 spark.py build plan.json --volume 1 --target "/Volumes/MyDrive/Spark"
```

4. 多盘用同一份计划，把编号改为 2、3、4，路径分别换成对应目录。支持逐盘插拔。每卷生成 `CONTENTS.txt` 和 `ARK_VOLUME_INFO.json`。下载中断时重跑同一命令，支持续传的来源会从断点继续。完成后逐卷校验。完整读取大盘需要较长时间。

```sh
python3 spark.py verify --target "/Volumes/MyDrive/Spark"
```

## 断网使用

在第 1 卷的火种文件夹中，Mac 双击 `START.command`，Windows 双击 `START.bat`，Linux 运行 `sh start.sh`。也可以打开终端执行下面第一行。工作台只监听本机，默认网址是 [127.0.0.1:18088](http://127.0.0.1:18088/)。关闭浏览器后服务仍在运行，**回启动窗口按 Ctrl+C**，等进程结束再从系统推出硬盘。

```sh
python3 spark.py serve
# 只读书，不启用模型
python3 spark.py serve --reader-only
# 自定义目录或未被自动找到的分卷，可重复 --extra
python3 spark.py serve --extra "/Volumes/Books/Library2"
```

默认在常见挂载点寻找同一套方案的 `Spark` 文件夹，盘符变化不影响卷号。已连接的分卷可一起检索，未接入的会提示。换盘后重启工作台。用原文关键词搜索，英文资料可先搜英文短词，再请本地 AI 用中文解释。原始图表、地图、视频和交互页面需要另备适用的 [Kiwix 阅读器](https://kiwix.org/en/applications/)。工作台只提取可检索文本，每条最多读取前 4 MiB。

**断网前试一次**　重新启动工作台，搜「饮水与卫生」，再选一本已下载的书搜一个短词，点「问本地 AI」，打开引用核对原文。没有资料命中时会标明回答没有来源。AI 可能出错，老资料可能过时。医疗、饮水、用电、建筑等安全决策应核对最新权威标准并请专业人员判断。重建文明是项目愿景，资料不能保证实际结果。

## 常见问题

- **想先试一个小包**　用 [example.json](example.json) 做规划，或用自己的计划。在 `plan.json` 查找 `t4_devdocs_bash` 所在卷。给对应的 build 命令加 `--only t4_devdocs_bash`，约 0.57 MB。它只取这一包，不会装模型和引擎。去掉该选项重跑可继续整卷。
- **制作电脑和使用电脑不同**　制作时加 `--no-runtime`，然后在目标电脑仍联网时到第 1 卷运行 `python3 spark.py prepare`。它只准备本机阅读器和所需推理引擎。仍需目标电脑有 Python，不支持在空白系统上无依赖启动。
- **仅运行环境站点超时**　可先运行 `python3 spark.py probe --data-only`。模型和知识库来源均直连通过后，用 `--no-runtime` 先做资料盘。等网络恢复，在主盘运行 `python3 spark.py prepare`。
- **直连中断或文件校验失败**　保留 `.part` 再试。若源站拒绝续传或文件损坏，先将问题文件移到别处，再重试。固定版本可能下架，勿改计划中的网址或跳过校验。更新目录后另建方案，避免混用不同版本。
- **资料包太大或下载太慢**　重新按实际空闲量规划。不要把同一磁盘的共享空间重复计算。API 和图形向导共用同一套算法，终端可运行 `python3 spark.py plan example.json -o plan.json`。在 [助手说明](AGENTS.md) 可查配置选项。
- **文件从哪里来**　[模型](models.json) 来自魔搭的 Qwen 官方仓库，[阅读器与引擎](runtimes.json) 来自 PyPI 的 libzim 和 GitHub 的 llama.cpp。模型、引擎及部分资料固定 SHA-256，其余使用 ZIM 内置校验值检查传输损坏。Kiwix 内容来自 [Dotsrc](https://mirrors.dotsrc.org/kiwix/)、[FAU](https://ftp.fau.de/kiwix/) 和 [Kiwix](https://download.kiwix.org/) 的直连站点。各来源保留自己的许可、署名和地域限制，请在获准范围内下载与使用。
