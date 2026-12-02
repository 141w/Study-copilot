# Wireshark TCP 与 DNS 抓包分析实验指南

> 来源：Wireshark 官方用户指南与显示过滤器文档、中国科学技术大学《实验 4 Internet 应用实例分析》、浙江大学《Lab1 网络协议分析（详解版）》，结合《计算机网络（第 8 版）》第 3、4、5、6 章实验要求整理。
> 定位：面向课程的工程实践语料，覆盖三次握手、四次挥手、DNS 查询、ARP 解析四类必做观测，可直接用于实验报告与答辩演示。
> 对应教材：第 5 章 5.9（连接管理）、第 6 章 6.1（DNS）、第 4 章 4.2.4（ARP）、第 3 章 3.3（以太网帧）。

## 1. 环境准备

| 项目 | 要点 |
|---|---|
| 软件 | Wireshark 4.x；Windows 安装时勾选 Npcap（抓包驱动） |
| 权限 | macOS 安装时勾选 ChmodBPF；Linux 需 `dumpcap` 具备 cap_net_raw 能力或用 sudo；否则只能看到本机部分流量 |
| 网卡 | 选择实际承载业务的接口（Wi-Fi 或以太网），不要选 Loopback 或虚拟网卡，除非专门测试本机回环 |
| 混杂模式 | 交换式网络中默认只能看到本机进出流量；要抓他人流量需交换机镜像端口或集线器 |
| 时间显示 | View → Time Display Format → Seconds Since Previous Displayed Packet，便于看 RTT |
| 相对序号 | Edit → Preferences → Protocols → TCP → Relative sequence numbers，默认开启；写报告时注明是相对值 |

## 2. 两种过滤器不能混用

- **捕获过滤器（Capture Filter，BPF 语法）**：在抓包前生效，减少落盘数据量。例：`tcp port 80`、`udp port 53`、`host 192.168.1.100`、`arp`。
- **显示过滤器（Display Filter，Wireshark 语法）**：在抓包后生效，不影响已捕获数据。例：`tcp.flags.syn == 1`、`dns`、`arp.opcode == 1`。

常见错误是把显示过滤器语法填进捕获过滤器输入框（如 `tcp.flags.syn==1`），导致捕获失败或抓到空文件。记忆方法：捕获过滤器只能写"协议 + 地址 + 端口"这类 BPF 原语，不能写字段比较。

## 3. 实验一：TCP 三次握手

**目的**：验证 SYN / SYN+ACK / ACK 三报文的序号与标志位关系。

**步骤**：

1. 关闭无关应用与浏览器标签，减少背景流量；
2. 开始捕获，选择正确网卡；
3. 访问 `http://neverssl.com` 或 `http://example.com`（必须是 HTTP，不要 HTTPS，否则只能看到 TLS 密文）；
4. 页面加载完成后停止捕获，保存为 `tcp_handshake.pcapng`；
5. 显示过滤器输入 `tcp.flags.syn == 1`，应看到两条报文：客户端 SYN（ACK=0）与服务端 SYN+ACK（ACK=1）；
6. 右键第一条 SYN → Conversation Filter → TCP，过滤出整条连接（`tcp.stream eq N`）。

**记录表模板**：

| 项目 | 客户端 → 服务端 | 服务端 → 客户端 |
|---|---|---|
| IP 地址 | | |
| 端口 | | |
| 标志位 | SYN | SYN, ACK |
| 相对 Seq | 0 | 0 |
| 相对 Ack | — | 1 |
| 窗口大小 | | |
| MSS 选项 | | |
| 窗口扩大因子 | | |

**核对要点**：第三条 ACK 的 Seq 应为 1、Ack 应为 1；若服务端先收到 SYN 但客户端没回 ACK，会在抓包中看到服务端重传 SYN+ACK，这正好对应"半连接"现象。

## 4. 实验二：四次挥手与 TIME-WAIT

**步骤**：

1. 在同一条连接上，关闭浏览器标签后继续观察 10–20 秒；
2. 显示过滤器 `tcp.flags.fin == 1`，应看到两个 FIN（主动关闭方与被动关闭方各一）；
3. 用 `tcp.stream eq N` 查看完整序列：FIN+ACK → ACK → FIN+ACK → ACK；
4. 观察主动关闭方是否进入 TIME-WAIT：该连接结束后，同一四元组短时间内不能再建连，Wireshark 的 `tcp.analysis` 可能提示端口复用问题。

**核对要点**：若中间只看到"FIN → ACK → FIN → ACK"四条，说明是标准四次挥手；若看到 FIN 与 ACK 合并为 3 条，说明被动方没有待发数据，属于正常优化，不要误判为"三次挥手"。

## 5. 实验三：DNS 查询

**步骤**：

1. 清空本机 DNS 缓存：
   - Windows：`ipconfig /flushdns`
   - macOS：`sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder`
   - Linux：`sudo systemd-resolve --flush-caches`
2. 捕获过滤器填 `udp port 53`（或显示过滤器 `dns`），开始抓包；
3. 执行 `nslookup www.example.com`，或 `dig www.example.com @8.8.8.8`；
4. 停止捕获，找到 Standard query 与 Standard query response 两条报文；
5. 展开 `Domain Name System` 层，核对 Transaction ID、Flags、Questions、Answers 四个区。

**记录表模板**：

| 项目 | 查询报文 | 响应报文 |
|---|---|---|
| 本机 IP:端口 | | |
| DNS 服务器 IP:端口 | | 53 |
| 传输层协议 | UDP（超长响应或区域传送时用 TCP） | 同左 |
| Transaction ID | | 应与查询一致 |
| 查询名 / 类型 | | |
| 回答记录（A/AAAA/CNAME） | — | |

**扩展命令**（记录每条命令的输出）：

| 查询目标 | 命令 |
|---|---|
| IPv4 地址 | `dig www.baidu.com @8.8.8.8` |
| IPv6 地址 | `dig -t aaaa jw.example.edu.cn @8.8.8.8` |
| 反向解析 | `dig -x 202.38.75.11 @8.8.8.8` |
| 邮件交换记录 | `dig -t mx mail.example.edu.cn @8.8.8.8` |
| 别名记录 | `dig -t cname i.example.edu.cn @8.8.8.8` |
| 域名服务器 | `dig -t ns example.com @8.8.8.8` |

**核对要点**：DNS 默认走 UDP 53；响应超过 512 字节（未启用 EDNS0）或区域传送（AXFR）时切换为 TCP 53。若只看到查询没有响应，检查是否被本机防火墙拦截或被运营商 DNS 劫持。

## 6. 实验四：ARP 解析

**步骤**：

1. 查看当前缓存：Windows `arp -a`；macOS/Linux `arp -a` 或 `ip neigh`；
2. 选择一个同网段但缓存中没有的地址（如网关或同实验室机器），先 `ping` 一次触发解析；
3. 显示过滤器 `arp`，应看到一条广播请求与一条单播应答；
4. 展开字段：Hardware type=1、Protocol type=0x0800、Opcode=1/2、Sender/Target MAC 与 IP；
5. 对照第 4 章跨网段结论：访问外网时，业务数据帧的目的 MAC 应是网关 MAC，不是目标服务器 MAC。

## 7. 常见问题排查

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 只看到 SYN 反复重传 | 服务端不可达、端口未监听、被防火墙丢弃 | 先 `telnet`/`nc` 测端口，再看是否有 RST 返回 |
| 抓到大量 Retransmission | 链路丢包、网卡 offload、抓包点位置不当 | 关闭网卡校验和卸载（Checksum Offload）后复测 |
| HTTPS 页面看不到 HTTP 报文 | TLS 加密 | 改用 HTTP 站点；或配置 `SSLKEYLOGFILE` 解密 |
| 看不到 DNS 报文 | 命中本地缓存、走了 DoH/DoT | 先清缓存；关闭浏览器"安全 DNS"再试 |
| 时间列是绝对时间，算不出 RTT | 时间显示格式未改 | 切换为"距上一帧的秒数" |
| 序号是 0/1 而非随机大数 | 开启了相对序号 | 报告中注明"相对序号"，或关闭该选项看原始值 |

## 8. 实验报告模板（建议评分点）

1. **目的与原理**（10%）：用一句话说明该实验验证的协议机制；
2. **环境与过滤器**（10%）：网卡、捕获过滤器、显示过滤器、清缓存命令；
3. **抓包截图**（30%）：每条关键报文一张，需包含序号、时间、源/目的、协议、Info 列；
4. **字段记录表**（30%）：按本文模板填写，空项要说明原因；
5. **分析与结论**（20%）：解释序号递推、窗口变化、TIME-WAIT 作用、ARP 逐跳解析等，不能只贴图不分析。

## 9. 与教材第 8 版的对应关系

- 第 3 章 3.3 以太网 MAC 层：对应 ARP 帧与广播地址；
- 第 4 章 4.2.4 ARP、4.3 转发：对应实验四的逐跳 MAC 变化；
- 第 5 章 5.9 连接管理：对应实验一、实验二的握手与挥手；
- 第 6 章 6.1 DNS：对应实验三的查询/响应结构。

## 10. tshark 命令行复现（无图形界面时）

Wireshark 自带的 `tshark` 可在服务器或远程环境完成同样的实验，便于把结果写进脚本与报告：

```bash
# 列出网卡
tshark -D

# 抓 10 秒 TCP 80 端口流量到文件
tshark -i en0 -f "tcp port 80" -a duration:10 -w tcp.pcapng

# 统计三次握手的 SYN 报文
tshark -r tcp.pcapng -Y "tcp.flags.syn==1" -T fields \
  -e frame.number -e ip.src -e tcp.srcport -e ip.dst -e tcp.dstport -e tcp.flags

# 导出 DNS 查询名与回答
tshark -r dns.pcapng -Y "dns" -T fields \
  -e dns.id -e dns.qry.name -e dns.a

# 统计重传
tshark -r tcp.pcapng -Y "tcp.analysis.retransmission" -T fields -e frame.number
```

要点：`-f` 是捕获过滤器（BPF），`-Y` 是显示过滤器，二者语法不同；`-T fields -e` 适合批量导出后交给表格工具统计。

## 11. 常见扣分点与评分细则

| 扣分点 | 说明 | 建议 |
|---|---|---|
| 只截图不分析 | 报告主体是图，没有序号递推、窗口变化的解释 | 每张图配 2–3 句机制说明 |
| 相对序号当真实序号 | 把 0/1 写成"初始序号为 0" | 注明"相对序号"，或关闭相对序号选项 |
| 混淆捕获/显示过滤器 | 显示过滤器语法填进捕获框导致空文件 | 记住 `-f`/`-Y` 的分工 |
| DNS 实验未清缓存 | 抓不到查询报文 | 按系统命令清缓存并关闭浏览器 DoH |
| HTTPS 页面找 HTTP 报文 | 只能看到 TLS 记录 | 换 HTTP 站点或配置密钥日志 |
| ARP 结论写错 | 跨网段写成"解析目标主机 MAC" | 明确"解析下一跳网关 MAC" |
| 报告缺环境信息 | 无法复现 | 记录网卡、过滤器、系统版本 |

评分建议（百分制）：原理与目的 10 分、环境与过滤器 10 分、抓包证据 30 分、字段表 30 分、分析结论 20 分。字段表允许个别空项，但必须写明"为何为空"（例如请求报文的 Target MAC 本就无意义）。

## 12. 安全与合规提示

抓包会完整记录报文首部，可能包含内网地址、域名、Cookie、账号标识等个人信息，属于敏感操作，实验时必须遵守三条底线：

1. **只抓自己的流量**：在个人设备、个人测试账号上操作，不抓取同宿舍、同办公室他人的通信；
2. **不在公共网络长期抓包**：公共 Wi-Fi 下抓包既涉及他人隐私，也可能违反网络使用协议；
3. **报告脱敏**：提交前对公网 IP、Cookie、用户名等字段打码，保留可验证协议行为的字段即可。

若课程要求分析校园网流量，应使用教师提供的样例 pcap 文件，而不是在真实校园网中旁路抓取。

边界说明：本指南不覆盖 TLS 握手解密细节与 QUIC 抓包（后者见同目录 `03_RFC9114_HTTP3与QUIC核心特性.md`），也不涉及交换机镜像端口配置。
