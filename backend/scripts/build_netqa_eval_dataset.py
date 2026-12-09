"""Build Net-Eval 100 题真实教学评测基准数据集.

Constructs 100 structured evaluation questions across 4 pedagogical subsets:
- Subset A (30): 基础概念定义与机制题 (Concept Definition & Principles)
- Subset B (30): 先修依赖溯源题 (Prerequisite Traceability, tests PCR)
- Subset C (25): 同位易混对比题 (Concept Disambiguation, tests DP)
- Subset D (15): 综合分析高阶题 (Comprehensive Multi-protocol Analysis)
"""

import json
from pathlib import Path

OUT_DIR = Path("../graduation-design/netqa_corpus/_derived/netqa_eval_v1")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 100 benchmark questions rigorously designed from Xie Xiren courseware & 408 exam
questions = []

# --- Subset A: 基础概念定义与机制题 (30 items: eval:A:01 ~ eval:A:30) ---
subset_a_raw = [
    ("什么是计算机网络协议？协议的三要素（语法、语义、同步）各自包含什么含义？", ["NET_CON_Protocol", "NET_CON_Syntax", "NET_CON_Semantics", "NET_CON_Timing"]),
    ("简述分层网络体系结构的主要优点，以及五层协议体系结构自下而上的层级划分。", ["NET_CON_Layering", "NET_CON_FiveLayerModel", "NET_CON_Architecture"]),
    ("什么是服务访问点 SAP？协议数据单元 PDU 与服务数据单元 SDU 有什么关系？", ["NET_CON_SAP", "NET_CON_PDU", "NET_DS_SDU", "NET_CON_Service"]),
    ("简述电路交换、报文交换与分组交换三种数据交换方式的原理与传输特点。", ["NET_CON_CircuitSwitch", "NET_CON_PacketSwitch", "NET_CON_MessageSwitch"]),
    ("什么是端到端往返时延 RTT？时延带宽积的物理意义是什么？", ["NET_CON_RTT", "NET_CON_BDP", "NET_CON_Delay"]),
    ("奈奎斯特定理和香农公式分别给出了什么物理极限？信噪比对信道容量有何影响？", ["NET_CON_Nyquist", "NET_CON_Shannon", "NET_CON_SNR", "NET_CON_Capacity"]),
    ("常用的导引型传输媒体（双绞线、同轴电缆、光纤）各自的传输特点和适用场景是什么？", ["NET_HW_TwistedPair", "NET_HW_CoaxialCable", "NET_HW_OpticalFiber"]),
    ("单模光纤与多模光纤在光线传输机理、光源与传输距离上有何不同？", ["NET_CON_SingleModeFiber", "NET_CON_MultiModeFiber", "NET_HW_OpticalFiber"]),
    ("什么是统计时分复用 STDM？它与普通时分复用 TDM 相比如何提高信道利用率？", ["NET_ALG_STDM", "NET_ALG_TDM", "NET_CON_ChannelUtil"]),
    ("波分复用 WDM 与码分复用 CDMA 的基本工作原理分别是什么？", ["NET_ALG_WDM", "NET_ALG_CDMA", "NET_CON_Multiplexing"]),
    ("数据链路层的三个基本问题（封装成帧、透明传输、差错检测）分别如何解决？", ["NET_CON_DataLink", "NET_CON_Encapsulation", "NET_CON_Transparent", "NET_CON_ErrorDetect"]),
    ("PPP 协议的帧格式包含哪些字段？字节填充法与零比特填充法分别如何实现透明传输？", ["NET_CON_PPP", "NET_DS_PPPFrame", "NET_ALG_ByteStuffing", "NET_ALG_BitStuffing"]),
    ("以太网 CSMA/CD 协议的要点是什么？为什么说以太网只能进行半双工通信？", ["NET_ALG_CSMACD", "NET_CON_Ethernet", "NET_CON_HalfDuplex"]),
    ("什么是争用期？为什么以太网规定了最小帧长？最小帧长如何根据争用期计算？", ["NET_CON_Contention", "NET_CON_MinFrameLen", "NET_ALG_CSMACD"]),
    ("以太网交换机自学习算法的建立与转发表更新机制是怎样工作的？", ["NET_HW_Switch", "NET_CON_SelfLearning", "NET_DS_ForwardTable"]),
    ("什么是冲突域与广播域？集线器、网桥与以太网交换机分别如何隔离冲突域与广播域？", ["NET_CON_CollisionDomain", "NET_CON_BroadcastDomain", "NET_HW_Hub", "NET_HW_Switch"]),
    ("虚拟局域网 VLAN 的作用是什么？802.1Q 帧中的 VLAN 标记字段包含哪些内容？", ["NET_CON_VLAN", "NET_DS_VLANTag", "NET_CON_Ethernet"]),
    ("分类的 IP 地址是如何划分的？A类、B类、C类地址的网络号与主机号范围是什么？", ["NET_CON_ClassfulIP", "NET_CON_NetHost", "NET_CON_IPv4"]),
    ("什么是子网掩码？如何通过子网掩码和 IP 地址计算网络地址和广播地址？", ["NET_CON_SubnetMask", "NET_CON_Subnet", "NET_CON_IPv4"]),
    ("无分类编址 CIDR 是如何表示网络前缀的？路由聚合（超网）有何工程意义？", ["NET_CON_CIDR", "NET_CON_Supernet", "NET_CON_RouteAggregation"]),
    ("地址解析协议 ARP 的工作机制是什么？ARP 报文是如何在局域网内广播和响应的？", ["NET_ALG_ARP", "NET_CON_MACAddress", "NET_CON_IPv4"]),
    ("ICMP 报文有哪两类？Ping 命令和 Tracert 命令分别利用了 ICMP 的什么报文？", ["NET_ALG_ICMP", "NET_ALG_PING", "NET_ALG_Traceroute", "NET_CON_ICMPError"]),
    ("内部网关协议 RIP 的路由更新规则与距离向量算法是怎样运作的？", ["NET_ALG_RIP", "NET_ALG_DistanceVector", "NET_DS_DistVectorTable"]),
    ("开放最短路径优先 OSPF 协议为什么采用洪泛法与链路状态数据库 LSDB？", ["NET_ALG_OSPF", "NET_ALG_LinkState", "NET_DS_LSDB", "NET_ALG_Flooding"]),
    ("边界网关协议 BGP 为什么不能只寻找最佳路由？路径向量路由选择的原理是什么？", ["NET_ALG_BGP", "NET_HW_BGPSpeaker", "NET_CON_ASPath"]),
    ("网络地址转换 NAT 与网络地址端口转换 NAPT 的映射原理是什么？", ["NET_CON_NAT", "NET_CON_NAPT", "NET_CON_NATTable"]),
    ("简述 IPv6 相比 IPv4 的主要技术改进，包括基本首部格式与地址表示方法。", ["NET_CON_IPv6", "NET_DS_IPv6BaseHeader", "NET_CON_ColonHex"]),
    ("运输层端口号的作用是什么？熟知端口号、登记端口号与短暂端口号的范围分别是什么？", ["NET_CON_Port", "NET_CON_WellKnownPort", "NET_CON_Transport"]),
    ("域名系统 DNS 的层次结构是怎样的？递归查询与迭代查询在解析域名时有何差异？", ["NET_ALG_DNS", "NET_CON_DomainName", "NET_CON_IterativeQuery", "NET_CON_RecursiveQuery"]),
    ("HTTP 协议中持续连接与非持续连接有什么区别？流水线方式如何降低页面加载时延？", ["NET_ALG_HTTP", "NET_CON_PersistentHTTP", "NET_CON_Delay"]),
]

for i, (q, targets) in enumerate(subset_a_raw, start=1):
    questions.append({
        "id": f"eval:A:{i:02d}",
        "subset": "A",
        "title": f"A-{i:02d} · 基础定义",
        "query": q,
        "target_concepts": targets,
        "prerequisite_gold_concepts": [],
        "contrast_gold_pairs": [],
    })

# --- Subset B: 先修依赖溯源题 (30 items: eval:B:01 ~ eval:B:30, evaluates PCR) ---
subset_b_raw = [
    (
        "为什么 TCP 建立连接需要三次握手而不是两次？序号与确认号在其中起什么作用？",
        ["NET_CON_ThreeWayHandshake", "NET_ALG_TCP"],
        ["NET_CON_SequenceNum", "NET_CON_Ack", "NET_CON_Header", "NET_DS_TCPHeader"]
    ),
    (
        "TCP 拥塞控制中的慢开始算法为什么依赖往返时延 RTT 和确认机制？",
        ["NET_ALG_SlowStart", "NET_CON_CongestionControl"],
        ["NET_CON_RTT", "NET_CON_Ack", "NET_CON_SlidingWindow", "NET_CON_CongestionWindow"]
    ),
    (
        "深入解释快重传算法原理：为什么收到 3 个重复确认 ACK 就判断发生了丢包？",
        ["NET_ALG_FastRetransmit", "NET_CON_CongestionControl"],
        ["NET_CON_Ack", "NET_CON_SequenceNum", "NET_CON_TripleDupACK", "NET_CON_SlidingWindow"]
    ),
    (
        "滑动窗口流量控制机制是如何依据接收窗口 rwnd 调整发送端发送速率的？",
        ["NET_CON_FlowControl", "NET_CON_SlidingWindow"],
        ["NET_CON_SendWindow", "NET_CON_RecvWindow", "NET_CON_SequenceNum", "NET_CON_Ack"]
    ),
    (
        "连续 ARQ 协议为什么必须采用累积确认机制？它与停止等待协议有什么先修继承关系？",
        ["NET_CON_ContinuousARQ", "NET_CON_ARQ"],
        ["NET_ALG_StopWait", "NET_CON_SlidingWindow", "NET_CON_SequenceNum", "NET_CON_Ack"]
    ),
    (
        "为什么子网划分和 CIDR 无分类编址必须先理解子网掩码的作用？",
        ["NET_CON_CIDR", "NET_CON_Subnet"],
        ["NET_CON_SubnetMask", "NET_CON_IPv4", "NET_CON_NetHost"]
    ),
    (
        "路由器执行最长前缀匹配算法的前提是什么？它与二叉线索树查找有什么关联？",
        ["NET_ALG_LongestPrefix", "NET_CON_Forwarding"],
        ["NET_CON_CIDR", "NET_CON_RouteTable", "NET_HW_Router", "NET_DS_BinaryTrie"]
    ),
    (
        "为什么主机在跨局域网通信前必须先通过默认网关？ARP 协议在其中扮演什么前置角色？",
        ["NET_CON_IndirectDelivery", "NET_CON_DefaultGateway"],
        ["NET_ALG_ARP", "NET_CON_MACAddress", "NET_CON_IPv4", "NET_HW_Router"]
    ),
    (
        "NAT 网络地址转换机制为什么必须记录并重写 TCP/UDP 传输层端口号？",
        ["NET_CON_NAPT", "NET_CON_NAT"],
        ["NET_CON_Port", "NET_CON_IPv4", "NET_ALG_TCP", "NET_ALG_UDP"]
    ),
    (
        "IP 数据报在传输过程中发生分片的前提是什么？DF、MF 与片偏移字段如何协同？",
        ["NET_CON_Fragmentation", "NET_DS_IPDatagram"],
        ["NET_CON_MTU", "NET_DS_HeaderLen", "NET_DS_TotalLen", "NET_DS_Identification"]
    ),
    (
        "距离矢量算法中'坏消息传播得慢'导致路由环路的根本原因是什么？水平分割如何解决它？",
        ["NET_STATE_BadNewsSlow", "NET_ALG_DistanceVector"],
        ["NET_STATE_RoutingLoop", "NET_ALG_RIP", "NET_DS_DistVectorTable"]
    ),
    (
        "OSPF 协议使用 Dijkstra 算法计算最短路径树的前提是什么？LSDB 数据库如何同步？",
        ["NET_ALG_Dijkstra", "NET_ALG_OSPF"],
        ["NET_ALG_LinkState", "NET_DS_LSDB", "NET_ALG_Flooding", "NET_DS_HelloPacket"]
    ),
    (
        "以太网交换机自学习算法为什么依赖数据帧的源 MAC 地址而不是目的 MAC 地址？",
        ["NET_CON_SelfLearning", "NET_HW_Switch"],
        ["NET_CON_MACAddress", "NET_DS_EthernetV2Frame", "NET_DS_ForwardTable"]
    ),
    (
        "生成树协议 STP 为什么必须消除二层网络环路？二层环路为什么会引发广播风暴？",
        ["NET_ALG_STP", "NET_STATE_BroadcastStorm"],
        ["NET_STATE_RoutingLoop", "NET_CON_BroadcastFrame", "NET_HW_Switch"]
    ),
    (
        "PPP 协议在建立物理连接后，为什么必须依次经历 LCP 协商和 NCP 协商阶段？",
        ["NET_CON_PPP", "NET_DS_PPPFrame"],
        ["NET_CON_LCP", "NET_CON_NCP", "NET_STATE_LinkDead", "NET_CON_DataLink"]
    ),
    (
        "CSMA/CD 协议中的二进制指数退避算法为什么依赖争用期和往返时延 2τ？",
        ["NET_ALG_BinaryBackoff", "NET_ALG_CSMACD"],
        ["NET_CON_Contention", "NET_CON_PropDelay", "NET_CON_MinFrameLen"]
    ),
    (
        "无线局域网 CSMA/CA 为什么不能直接采用 CSMA/CD？隐蔽站问题如何驱动 RTS/CTS 机制？",
        ["NET_ALG_CSMACA", "NET_STATE_HiddenStation"],
        ["NET_ALG_CSMACD", "NET_ALG_RTSCTS", "NET_CON_VirtualCS", "NET_CON_IFS"]
    ),
    (
        "为什么 TCP 连接释放需要四次挥手？TIME-WAIT 状态等待 2MSL 的必要性是什么？",
        ["NET_CON_FourWayTeardown", "NET_STATE_TimeWait"],
        ["NET_CON_2MSL", "NET_DS_FINFlag", "NET_DS_ACKFlag", "NET_CON_SequenceNum"]
    ),
    (
        "TCP 报文段的检验和计算为什么必须加入 12 字节的伪首部？",
        ["NET_CON_Checksum", "NET_DS_TCPHeader"],
        ["NET_CON_IPv4", "NET_DS_ProtocolField", "NET_ALG_TCP"]
    ),
    (
        "Karn 算法在计算加权平均往返时间 RTTs 时，为什么规定只要报文段重传就不采用其 RTT 样本？",
        ["NET_ALG_Karn", "NET_CON_RTO"],
        ["NET_CON_RTT", "NET_CON_TimeoutRetrans", "NET_CON_Ack"]
    ),
    (
        "零窗口死锁是如何形成的？TCP 持续计时器如何打破零窗口死锁僵局？",
        ["NET_STATE_ZeroWindow", "NET_CON_FlowControl"],
        ["NET_CON_RecvWindow", "NET_CON_SendWindow", "NET_CON_Ack"]
    ),
    (
        "接收方糊涂窗口综合症产生的成因是什么？Nagle 算法如何从发送端配合缓解它？",
        ["NET_STATE_SillyWindow", "NET_ALG_Nagle"],
        ["NET_CON_MSS", "NET_CON_RecvWindow", "NET_CON_SendWindow"]
    ),
    (
        "为什么说网络层提供的 IP 服务是'无连接和尽最大努力交付'的？它如何影响传输层设计？",
        ["NET_CON_BestEffort", "NET_CON_NetworkLayer"],
        ["NET_CON_IP", "NET_ALG_TCP", "NET_ALG_UDP", "NET_CON_PacketLoss"]
    ),
    (
        "电子邮件系统为什么不能直接使用传输层 TCP 传输中文和附件？MIME 是如何拓展的？",
        ["NET_CON_MIME", "NET_ALG_SMTP"],
        ["NET_ALG_Base64", "NET_ALG_TCP", "NET_CON_Port"]
    ),
    (
        "DHCP 协议为什么在客户端获取 IP 地址前必须使用 0.0.0.0 和广播地址 255.255.255.255？",
        ["NET_ALG_DHCP", "NET_CON_BroadcastFrame"],
        ["NET_CON_IPv4", "NET_ALG_UDP", "NET_CON_Port"]
    ),
    (
        "公钥密码体制（非对称加密）为什么必须配合数字证书与 CA 才能防范中间人攻击？",
        ["NET_CON_CA", "NET_STATE_MITM"],
        ["NET_ALG_PublicKey", "NET_CON_DigitalSignature", "NET_CON_X509"]
    ),
    (
        "报文鉴别码 MAC 是如何由密码散列函数演化而来的？它与数字签名的防篡改原理有何继承关系？",
        ["NET_CON_MACDigest", "NET_CON_DigitalSignature"],
        ["NET_ALG_Hash", "NET_ALG_MD5", "NET_ALG_SHA1", "NET_CON_Key"]
    ),
    (
        "IPsec 协议中，封装安全有效载荷 ESP 相比鉴别首部 AH 增加了什么先修加密机制？",
        ["NET_CON_IPsecESP", "NET_ALG_IPsec"],
        ["NET_CON_IPsecAH", "NET_CON_Confidentiality", "NET_ALG_SymmetricKey", "NET_DS_SecurityAssoc"]
    ),
    (
        "SSL/TLS 握手协议在建立安全会话前，是如何利用对称加密与非对称加密协商会话密钥的？",
        ["NET_ALG_SSL", "NET_CON_SessionKey"],
        ["NET_ALG_PublicKey", "NET_ALG_SymmetricKey", "NET_CON_CA", "NET_CON_ThreeWayHandshake"]
    ),
    (
        "流式音频视频播放中，播放缓存是如何平滑网络时延抖动以保证连续播放的？",
        ["NET_DS_PlayoutBuffer", "NET_CON_Jitter"],
        ["NET_CON_StreamingMedia", "NET_CON_Delay", "NET_ALG_RTP"]
    ),
]

for i, (q, targets, prereqs) in enumerate(subset_b_raw, start=1):
    questions.append({
        "id": f"eval:B:{i:02d}",
        "subset": "B",
        "title": f"B-{i:02d} · 先修溯源",
        "query": q,
        "target_concepts": targets,
        "prerequisite_gold_concepts": prereqs,
        "contrast_gold_pairs": [],
    })

# --- Subset C: 同位易混对比题 (25 items: eval:C:01 ~ eval:C:25, evaluates DP) ---
subset_c_raw = [
    (
        "比较 TCP 与 UDP 在连接性、可靠性、传输开销、首部大小与适用场景上的主要差异。",
        ["NET_ALG_TCP", "NET_ALG_UDP"],
        [("TCP 协议", "UDP 协议")]
    ),
    (
        "深入对比电路交换与分组交换在信道利用率、建立时延、突发数据适应性上的区别。",
        ["NET_CON_CircuitSwitch", "NET_CON_PacketSwitch"],
        [("电路交换", "分组交换")]
    ),
    (
        "对比虚电路服务与数据报服务在端到端连接、路由选择、故障健壮性与分组顺序上的差异。",
        ["NET_CON_VirtualCircuit", "NET_CON_DatagramService"],
        [("虚电路服务", "数据报服务")]
    ),
    (
        "辨析流量控制与拥塞控制在作用对象、控制目的、触发信号与反馈机制上的本质区别。",
        ["NET_CON_FlowControl", "NET_CON_CongestionControl"],
        [("流量控制", "拥塞控制")]
    ),
    (
        "对比距离矢量路由算法（RIP）与链路状态路由算法（OSPF）在信息交换内容、范围与收敛速度上的差异。",
        ["NET_ALG_DistanceVector", "NET_ALG_LinkState"],
        [("距离矢量算法", "链路状态算法")]
    ),
    (
        "比较集线器（Hub）与交换机（Switch）在工作层次、冲突域隔离、带宽共享与转发依据上的区别。",
        ["NET_HW_Hub", "NET_HW_Switch"],
        [("集线器", "交换机")]
    ),
    (
        "比较交换机（Switch）与路由器（Router）在分层模型、寻址方式、广播域隔离上的异同。",
        ["NET_HW_Switch", "NET_HW_Router"],
        [("交换机", "路由器")]
    ),
    (
        "对比物理地址（MAC 地址）与逻辑地址（IP 地址）在格式长度、层次归属、不可变性与转发作用上的差异。",
        ["NET_CON_MACAddress", "NET_CON_IPv4"],
        [("MAC 地址", "IPv4 地址")]
    ),
    (
        "对比后退 N 帧协议（GBN）与选择重传协议（SR）在发送窗口、接收窗口、重传开销与确认机制上的异同。",
        ["NET_ALG_GBN", "NET_ALG_SR"],
        [("后退 N 帧协议", "选择重传协议")]
    ),
    (
        "比较静态路由与动态路由在配置开销、网络规模适应性、拓扑自愈能力上的优缺点。",
        ["NET_CON_StaticRoute", "NET_CON_DynamicRoute"],
        [("静态路由", "动态路由")]
    ),
    (
        "对比单工、半双工与全双工三种信道通信方式的定义、数据传输方向与典型应用实例。",
        ["NET_CON_Simplex", "NET_CON_FullDuplex", "NET_CON_HalfDuplex"],
        [("单工通信", "全双工通信")]
    ),
    (
        "比较 DNS 域名解析中递归查询与迭代查询在服务器负担、查询链条与响应路径上的不同。",
        ["NET_CON_IterativeQuery", "NET_CON_RecursiveQuery"],
        [("迭代查询", "递归查询")]
    ),
    (
        "对比单播、广播与多播（组播）在通信范围、目的地址标识、网络带宽节省上的特点。",
        ["NET_CON_UnicastFrame", "NET_CON_BroadcastFrame", "NET_CON_Multicast"],
        [("单播帧", "广播帧")]
    ),
    (
        "深入辨析网络地址转换 NAT 与端到端加密之间的语义冲突及穿透难题。",
        ["NET_CON_NAT", "NET_CON_E2EEncryption"],
        [("NAT 转换", "端到端加密")]
    ),
    (
        "比较以太网 CSMA/CD 与无线局域网 CSMA/CA 在碰撞检测可行性、退避策略与信道预约机制上的区别。",
        ["NET_ALG_CSMACD", "NET_ALG_CSMACA"],
        [("CSMA/CD", "CSMA/CA 协议")]
    ),
    (
        "对比快速以太网（100BASE-T）与吉比特以太网（1000BASE-T）在帧格式、时钟频率与兼容性上的异同。",
        ["NET_CON_FastEthernet", "NET_CON_GigabitEthernet"],
        [("100BASE-T 快速以太网", "吉比特以太网")]
    ),
    (
        "比较对称密钥密码体制（如 AES/DES）与公钥密码体制（如 RSA）在加解密速度、密钥管理与安全性上的差异。",
        ["NET_ALG_SymmetricKey", "NET_ALG_PublicKey"],
        [("对称密钥密码体制", "公钥密码体制")]
    ),
    (
        "对比 DES 算法与 AES 算法在密钥长度、分组大小、抵抗暴力破解能力上的关键演进。",
        ["NET_ALG_DES", "NET_ALG_AES"],
        [("数据加密标准 DES", "高级加密标准 AES")]
    ),
    (
        "比较子网划分（Subnetting）与超网汇聚（CIDR / Supernetting）在地址掩码操作与路由表规模控制上的相反方向。",
        ["NET_CON_Subnet", "NET_CON_Supernet"],
        [("划分子网", "超网与路由聚合")]
    ),
    (
        "对比频分复用 FDM 与时分复用 TDM 在物理信道划分维度、技术实现与时延特性上的差异。",
        ["NET_ALG_FDM", "NET_ALG_TDM"],
        [("频分复用", "时分复用")]
    ),
    (
        "比较子网掩码（Subnet Mask）与 CIDR 斜线记法在表示网络前缀时的格式与灵活性差异。",
        ["NET_CON_SubnetMask", "NET_CON_CIDR"],
        [("子网掩码", "CIDR")]
    ),
    (
        "对比 CRC 循环冗余校验与 IP/TCP 首部检验和在检错能力、突发差错捕捉与计算复杂性上的不同。",
        ["NET_ALG_CRC", "NET_CON_Checksum"],
        [("CRC 校验", "校验和")]
    ),
    (
        "对比局域网内部主机寻址的 ARP 解析与交换机转发表自学习机制的定位与互补关系。",
        ["NET_ALG_ARP", "NET_DS_ForwardTable"],
        [("ARP 协议", "转发表")]
    ),
    (
        "比较停止等待协议与滑动窗口协议在信道利用率与序号空间开销上的显著差异。",
        ["NET_ALG_StopWait", "NET_CON_SlidingWindow"],
        [("停止等待协议", "滑动窗口")]
    ),
    (
        "对比 IPv4 与 IPv6 在地址空间、首部复杂度、分片机制、校验和与广播支持上的系统性差异。",
        ["NET_CON_IPv4", "NET_CON_IPv6"],
        [("IPv4 地址", "IPv6")]
    ),
]

for i, (q, targets, pairs) in enumerate(subset_c_raw, start=1):
    questions.append({
        "id": f"eval:C:{i:02d}",
        "subset": "C",
        "title": f"C-{i:02d} · 易混对比",
        "query": q,
        "target_concepts": targets,
        "prerequisite_gold_concepts": [],
        "contrast_gold_pairs": pairs,
    })

# --- Subset D: 综合分析高阶题 (15 items: eval:D:01 ~ eval:D:15) ---
subset_d_raw = [
    (
        "从在浏览器地址栏输入 URL 到页面完整渲染，详细分析 DNS、ARP、TCP 握手、HTTP 请求与响应的协同执行时序。",
        ["NET_ALG_HTTP", "NET_ALG_DNS", "NET_ALG_TCP", "NET_ALG_ARP"]
    ),
    (
        "主机 A 跨越多个路由器向远端主机 B 发送数据报时，分析数据帧的源 MAC、目的 MAC 与源 IP、目的 IP 的变换规则。",
        ["NET_CON_Forwarding", "NET_HW_Router", "NET_CON_MACAddress", "NET_CON_IPv4"]
    ),
    (
        "一台主机能成功 ping 通外网 IP 地址但无法通过域名打开网页，请按分层排障思路定位故障点及对应的检测命令。",
        ["NET_ALG_PING", "NET_ALG_DNS", "NET_CON_IP", "NET_ALG_ICMP"]
    ),
    (
        "分析在包含路由器和交换机的复杂校园网中，主机发送 ARP 请求、获取 IP、加入 VLAN 及访问外网全过程的协议交互。",
        ["NET_CON_VLAN", "NET_ALG_ARP", "NET_HW_Switch", "NET_HW_Router", "NET_ALG_DHCP"]
    ),
    (
        "某网络链路出现严重丢包与吞吐量骤降，结合 TCP 拥塞控制四种算法分析网络状态变迁与恢复全流程。",
        ["NET_CON_CongestionControl", "NET_ALG_SlowStart", "NET_ALG_CongestionAvoid", "NET_ALG_FastRetransmit", "NET_ALG_FastRecovery"]
    ),
    (
        "给定一个 /24 地址块，如何合理划分子网以满足 4 个不同部门（分别需要 60、30、15、10 台主机）的需求并给出子网掩码与可用范围？",
        ["NET_CON_Subnet", "NET_CON_CIDR", "NET_CON_SubnetMask", "NET_CON_IPv4"]
    ),
    (
        "分析 TCP 报文段在通过低 MTU 链路时发生 IP 分片，到达目的主机后如何利用首部标识、标志与片偏移字段实现重组。",
        ["NET_CON_Fragmentation", "NET_CON_MTU", "NET_DS_IPDatagram", "NET_DS_FragmentOffset"]
    ),
    (
        "分析移动终端在两个无线局域网 AP 间发生越区切换时，移动 IP 归属代理、外地代理与转交地址的信令同步过程。",
        ["NET_CON_MobileIP", "NET_CON_Handover", "NET_CON_HomeAgent", "NET_CON_CareOfAddress"]
    ),
    (
        "分析一台内网主机（私有 IP）经由 NAPT 路由器访问公网 Web 服务器时，NAPT 转换表项的动态生成与双向端口转换细节。",
        ["NET_CON_NAPT", "NET_CON_NAT", "NET_CON_PrivateAddress", "NET_CON_NATTable"]
    ),
    (
        "分析基于 HTTPS 访问银行系统时，从客户端发起连接到安全通信建立，SSL/TLS 握手阶段证书校验与会话密钥生成的完整过程。",
        ["NET_ALG_SSL", "NET_CON_CA", "NET_CON_SessionKey", "NET_CON_DigitalSignature"]
    ),
    (
        "分析 RIP 路由更新过程中，当某条链路突然中断后，距离矢量表在路由器间交叉更新产生慢收敛（计数到无穷）的数值演变过程。",
        ["NET_ALG_RIP", "NET_STATE_BadNewsSlow", "NET_STATE_RoutingLoop", "NET_DS_DistVectorTable"]
    ),
    (
        "分析在多区域 OSPF 自治系统中，主干区域路由器如何汇总链路状态通告 LSA，并利用 Dijkstra 算法计算出区域间路由。",
        ["NET_ALG_OSPF", "NET_CON_OSPFArea", "NET_ALG_Dijkstra", "NET_DS_LSDB"]
    ),
    (
        "结合 TCP 报文段首部各标志位（SYN、ACK、FIN、RST），分析攻击者伪造 SYN 泛洪攻击导致拒绝服务 DoS 的机理与防御策略。",
        ["NET_DS_SYNFlag", "NET_STATE_DoS", "NET_CON_ThreeWayHandshake", "NET_ALG_TCP"]
    ),
    (
        "分析 VoIP 实时语音通信中，SIP 呼叫建立、RTP 语音传输、RTCP 服务质量监控与播放缓存消除抖动的系统级协同工作原理。",
        ["NET_CON_VoIP", "NET_ALG_SIP", "NET_ALG_RTP", "NET_ALG_RTCP", "NET_DS_PlayoutBuffer"]
    ),
    (
        "分析软件定义网络 SDN 中，OpenFlow 交换机与集中式 SDN 控制器之间流表的下发、匹配、转发与传统路由架构的本质区别。",
        ["NET_CON_SDN", "NET_CON_Forwarding", "NET_CON_Routing", "NET_CON_SwitchFabric"]
    ),
]

for i, (q, targets) in enumerate(subset_d_raw, start=1):
    questions.append({
        "id": f"eval:D:{i:02d}",
        "subset": "D",
        "title": f"D-{i:02d} · 综合分析",
        "query": q,
        "target_concepts": targets,
        "prerequisite_gold_concepts": [],
        "contrast_gold_pairs": [],
    })

print(f"Total Net-Eval questions generated: {len(questions)}")
subset_counts = {}
for q in questions:
    subset_counts[q["subset"]] = subset_counts.get(q["subset"], 0) + 1
print("Subsets distribution:", subset_counts)

# Save to questions.jsonl
q_path = OUT_DIR / "questions.jsonl"
q_path.write_text(
    "\n".join(json.dumps(q, ensure_ascii=False) for q in questions) + "\n",
    encoding="utf-8"
)
print(f"Successfully saved 100 questions to {q_path}")
