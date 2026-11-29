"""Expand seed concepts to 500+ items and verify 100% corpus match."""
import json
import re
from pathlib import Path
from collections import Counter, defaultdict

CHUNKS_PATH_V3 = Path("../graduation-design/netqa_corpus/_derived/netqa_v3/chunks.jsonl")
CHUNKS_PATH_EXAM = Path("../graduation-design/netqa_corpus/_derived/netqa_exam_v1/chunks.jsonl")
SEED_PATH = Path("app/experimental/netqa/data/seed_concepts.json")

# Load existing
existing = json.loads(SEED_PATH.read_text(encoding="utf-8"))
print(f"Loaded {len(existing)} existing concepts")

alias_updates = {
    "NET_CON_EndToEnd": ["端到端原则", "端到端通信", "端到端的可靠交付", "单程端到端"],
    "NET_CON_Quantization": ["量化", "脉码调制", "PCM"],
    "NET_STATE_IPv4Exhaust": ["IPv4 地址枯竭", "地址枯竭", "IP 地址耗尽", "32 位地址已经耗尽", "地址空间最终将全部耗尽"],
    "NET_CON_BestEffort": ["尽力而为交付", "尽最大努力交付", "尽最大努力的交付", "最大努力交付"],
    "NET_ALG_LinkState": ["链路状态算法", "链路状态协议", "链路状态路由"],
    "NET_CON_SLAAC": ["无状态地址自动配置", "SLAAC", "即插即用", "自动配置"],
    "NET_CON_NeighborDiscovery": ["邻居发现", "邻站发现", "ND 协议", "Neighbor-Discovery"],
    "NET_CON_HotPotato": ["热土豆", "热土豆路由", "比较好的路由"],
    "NET_STATE_CongestionCollapse": ["拥塞崩溃", "死锁（吞吐量 = 0）", "网络性能恶化"],
    "NET_CON_E2EEncryption": ["端到端加密", "运输层安全", "端系统的加密"],
}

for c in existing:
    if c["id"] in alias_updates:
        c["aliases"] = alias_updates[c["id"]]

# Load all chunks
all_chunks = []
for p in (CHUNKS_PATH_V3, CHUNKS_PATH_EXAM):
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            all_chunks.append(json.loads(line))
full_text = "\n".join((c.get("unit_title") or "") + " " + (c.get("content") or "") for c in all_chunks)
print(f"Loaded {len(all_chunks)} chunks, full text: {len(full_text)} chars")

# Define the new concepts to add (spanning all 9 chapters & exam topics)
# Format: (id, name, type, [aliases])
new_candidates = [
    # --- Ch1 Architecture, Performance & Basics ---
    ("NET_CON_ARPANET", "ARPANET", "CONCEPT", ["ARPANET", "阿帕网"]),
    ("NET_CON_ISP", "互联网服务提供者", "CONCEPT", ["ISP", "互联网服务提供者", "因特网服务提供者"]),
    ("NET_CON_IXP", "互联网交换点", "CONCEPT", ["IXP", "互联网交换点"]),
    ("NET_CON_RFC", "RFC 文档", "CONCEPT", ["RFC"]),
    ("NET_CON_ClientServer", "客户-服务器方式", "CONCEPT", ["客户-服务器", "客户/服务器", "C/S 方式"]),
    ("NET_CON_CoreNetwork", "网络核心部分", "CONCEPT", ["核心部分", "网络核心"]),
    ("NET_CON_MessageSwitch", "报文交换", "CONCEPT", ["报文交换"]),
    ("NET_CON_StoreForward", "存储转发", "CONCEPT", ["存储转发"]),
    ("NET_CON_WAN", "广域网", "CONCEPT", ["广域网", "WAN"]),
    ("NET_CON_MAN", "城域网", "CONCEPT", ["城域网", "MAN"]),
    ("NET_CON_PAN", "个人区域网", "CONCEPT", ["个人区域网", "PAN"]),
    ("NET_CON_PublicNet", "公用网", "CONCEPT", ["公用网"]),
    ("NET_CON_PrivateNet", "专用网", "CONCEPT", ["专用网"]),
    ("NET_CON_AN", "接入网", "CONCEPT", ["接入网", "本地接入网"]),
    ("NET_CON_Rate", "速率", "CONCEPT", ["数据率", "额定速率"]),
    ("NET_CON_BDP", "时延带宽积", "CONCEPT", ["时延带宽积"]),
    ("NET_CON_LinkUtil", "链路利用率", "CONCEPT", ["链路利用率", "网络利用率"]),
    ("NET_CON_OSI", "OSI 参考模型", "CONCEPT", ["OSI", "开放系统互连基本参考模型", "七层协议"]),
    ("NET_CON_TCPIPModel", "TCP/IP 体系结构", "CONCEPT", ["TCP/IP 的体系结构", "四层协议"]),
    ("NET_CON_FiveLayerModel", "五层协议体系结构", "CONCEPT", ["五层协议的体系结构", "五层协议"]),
    ("NET_CON_Entity", "对等实体", "CONCEPT", ["实体", "对等层"]),
    ("NET_CON_SAP", "服务访问点", "CONCEPT", ["服务访问点", "SAP"]),
    ("NET_DS_SDU", "服务数据单元", "DATASTRUCTURE", ["服务数据单元", "SDU"]),
    ("NET_CON_Syntax", "语法", "CONCEPT", ["语法"]),
    ("NET_CON_Semantics", "语义", "CONCEPT", ["语义"]),
    ("NET_CON_Timing", "同步", "CONCEPT", ["同步"]),
    ("NET_CON_PhysicalLayer", "物理层", "CONCEPT", ["物理层"]),
    ("NET_CON_PresentationLayer", "表示层", "CONCEPT", ["表示层"]),
    ("NET_CON_SessionLayer", "会话层", "CONCEPT", ["会话层"]),
    ("NET_CON_Host", "主机", "CONCEPT", ["主机", "端系统", "端系统(host)"]),
    ("NET_HW_Server", "服务器", "HARDWARE", ["服务器"]),
    ("NET_HW_Client", "客户机", "HARDWARE", ["客户机", "客户"]),
    ("NET_CON_BrowserServer", "B/S 架构", "CONCEPT", ["B/S"]),

    # --- Ch2 Physical Layer ---
    ("NET_CON_MechChar", "机械特性", "CONCEPT", ["机械特性"]),
    ("NET_CON_ElecChar", "电气特性", "CONCEPT", ["电气特性"]),
    ("NET_CON_FuncChar", "功能特性", "CONCEPT", ["功能特性"]),
    ("NET_CON_ProcChar", "过程特性", "CONCEPT", ["过程特性"]),
    ("NET_CON_SyncTrans", "同步传输", "CONCEPT", ["同步传输", "同步通信"]),
    ("NET_CON_AsyncTrans", "异步传输", "CONCEPT", ["异步传输", "异步通信"]),
    ("NET_CON_CodeElement", "码元", "CONCEPT", ["码元", "码元传输速率", "波特"]),
    ("NET_ALG_QAM", "正交振幅调制", "ALGORITHM", ["QAM", "正交振幅调制"]),
    ("NET_ALG_FSK", "频移键控", "ALGORITHM", ["FSK", "频移键控"]),
    ("NET_ALG_ASK", "幅移键控", "ALGORITHM", ["ASK", "幅移键控"]),
    ("NET_ALG_PSK", "相移键控", "ALGORITHM", ["PSK", "相移键控"]),
    ("NET_CON_SNR", "信噪比", "CONCEPT", ["信噪比", "S/N"]),
    ("NET_STATE_ISI", "码间串扰", "STATE", ["码间串扰"]),
    ("NET_CON_GuidedMedia", "导引型传输媒体", "CONCEPT", ["导引型传输媒体", "导引型"]),
    ("NET_CON_UnguidedMedia", "非导引型传输媒体", "CONCEPT", ["非导引型传输媒体", "非导引型"]),
    ("NET_HW_TwistedPair", "双绞线", "HARDWARE", ["双绞线", "屏蔽双绞线", "无屏蔽双绞线", "UTP", "STP"]),
    ("NET_HW_CoaxialCable", "同轴电缆", "HARDWARE", ["同轴电缆"]),
    ("NET_HW_OpticalFiber", "光纤", "HARDWARE", ["光纤", "光缆", "光导纤维"]),
    ("NET_CON_MultiModeFiber", "多模光纤", "CONCEPT", ["多模光纤"]),
    ("NET_CON_SingleModeFiber", "单模光纤", "CONCEPT", ["单模光纤"]),
    ("NET_CON_Microwave", "微波通信", "CONCEPT", ["微波", "地面微波接力"]),
    ("NET_CON_Satellite", "卫星通信", "CONCEPT", ["卫星通信", "同步卫星"]),
    ("NET_ALG_STDM", "统计时分复用", "ALGORITHM", ["统计时分复用", "STDM", "异步时分复用"]),
    ("NET_ALG_WDM", "波分复用", "ALGORITHM", ["波分复用", "WDM", "密集波分复用", "DWDM"]),
    ("NET_DS_ChipSeq", "码片序列", "DATASTRUCTURE", ["码片", "码片序列"]),
    ("NET_CON_OrthogonalCode", "正交码片", "CONCEPT", ["正交", "规格化内积"]),
    ("NET_CON_SONET", "同步光纤网", "CONCEPT", ["SONET", "同步数字系列", "SDH"]),
    ("NET_CON_ADSL", "非对称数字用户线", "CONCEPT", ["ADSL", "非对称数字用户线", "xDSL"]),
    ("NET_ALG_DMT", "离散多音调", "ALGORITHM", ["离散多音调", "DMT"]),
    ("NET_CON_HFC", "光纤同轴混合网", "CONCEPT", ["光纤同轴混合网", "HFC"]),
    ("NET_HW_CableModem", "电缆调制解调器", "HARDWARE", ["电缆调制解调器", "Cable Modem"]),
    ("NET_CON_FTTx", "光纤到户", "CONCEPT", ["FTTx", "FTTH", "光纤到户"]),
    ("NET_CON_PON", "无源光网络", "CONCEPT", ["无源光网络", "PON", "EPON", "GPON"]),
    ("NET_HW_Repeater", "转发器", "HARDWARE", ["转发器", "中继器"]),
    ("NET_HW_Modem", "调制解调器", "HARDWARE", ["调制解调器", "Modem"]),
    ("NET_CON_BaudRate", "波特率", "CONCEPT", ["波特率", "调制速率"]),
    ("NET_CON_BitInterval", "比特时间", "CONCEPT", ["比特时间"]),

    # --- Ch3 Data Link Layer ---
    ("NET_CON_P2PChannel", "点对点信道", "CONCEPT", ["点对点信道"]),
    ("NET_CON_Link", "物理链路", "CONCEPT", ["物理链路", "链路"]),
    ("NET_CON_MTU", "最大传送单元", "CONCEPT", ["最大传送单元", "MTU"]),
    ("NET_DS_SOHEOT", "帧定界控制字符", "DATASTRUCTURE", ["SOH", "EOT", "转义字符 ESC"]),
    ("NET_DS_FCS", "帧检验序列", "DATASTRUCTURE", ["帧检验序列", "FCS"]),
    ("NET_CON_LCP", "链路控制协议", "CONCEPT", ["链路控制协议", "LCP"]),
    ("NET_CON_NCP", "网络控制协议", "CONCEPT", ["网络控制协议", "NCP"]),
    ("NET_DS_PPPFrame", "PPP 帧", "DATASTRUCTURE", ["PPP 帧", "PPP 协议的帧格式"]),
    ("NET_STATE_LinkDead", "链路静止状态", "STATE", ["链路静止"]),
    ("NET_HW_Adapter", "网络适配器", "HARDWARE", ["适配器", "网卡", "网络接口卡", "NIC"]),
    ("NET_CON_DIXEthernet", "DIX Ethernet V2 标准", "CONCEPT", ["DIX Ethernet V2", "以太网 V2"]),
    ("NET_CON_IEEE8023", "IEEE 802.3 标准", "CONCEPT", ["IEEE 802.3", "802.3"]),
    ("NET_CON_LLC", "逻辑链路控制子层", "CONCEPT", ["逻辑链路控制", "LLC"]),
    ("NET_CON_MACSublayer", "媒体接入控制子层", "CONCEPT", ["媒体接入控制", "MAC 子层", "MAC 层"]),
    ("NET_CON_MulticastPoint", "多点接入", "CONCEPT", ["多点接入"]),
    ("NET_CON_CarrierSense", "载波监听", "CONCEPT", ["载波监听", "边发送边监听"]),
    ("NET_CON_CollisionDetect", "碰撞检测", "CONCEPT", ["碰撞检测", "冲突检测"]),
    ("NET_STATE_FrameCollision", "帧碰撞冲突", "STATE", ["碰撞", "发生碰撞"]),
    ("NET_CON_JamSignal", "人为干扰信号", "CONCEPT", ["人为干扰信号", "强化碰撞"]),
    ("NET_CON_InterframeGap", "最小帧间间隔", "CONCEPT", ["9.6 μs", "96 比特时间"]),
    ("NET_DS_OUI", "组织唯一标识符", "DATASTRUCTURE", ["组织唯一标识符", "OUI"]),
    ("NET_CON_UnicastFrame", "单播帧", "CONCEPT", ["单站地址", "单播帧"]),
    ("NET_CON_BroadcastFrame", "广播帧", "CONCEPT", ["广播地址", "全 1 地址"]),
    ("NET_CON_MulticastFrame", "多播帧", "CONCEPT", ["多播地址"]),
    ("NET_CON_PromiscuousMode", "混杂方式", "CONCEPT", ["混杂方式", "混杂模式"]),
    ("NET_DS_EthernetV2Frame", "以太网 V2 MAC 帧", "DATASTRUCTURE", ["以太网 V2 的 MAC 帧", "MAC 帧的格式"]),
    ("NET_STATE_InvalidFrame", "无效 MAC 帧", "STATE", ["无效的 MAC 帧", "无效帧"]),
    ("NET_HW_Bridge", "网桥", "HARDWARE", ["网桥", "透明网桥"]),
    ("NET_ALG_STP", "生成树协议", "ALGORITHM", ["生成树协议", "STP", "生成树算法"]),
    ("NET_STATE_BroadcastStorm", "广播风暴", "STATE", ["广播风暴", "兜圈子"]),
    ("NET_CON_StoreForwardSwitch", "存储转发方式交换", "CONCEPT", ["存储转发方式"]),
    ("NET_CON_CutThroughSwitch", "直通方式交换", "CONCEPT", ["直通方式", "直通交换"]),
    ("NET_DS_VLANTag", "802.1Q VLAN 标记", "DATASTRUCTURE", ["802.1Q", "VLAN 标记", "VID"]),
    ("NET_CON_FastEthernet", "100BASE-T 快速以太网", "CONCEPT", ["100BASE-T", "快速以太网"]),
    ("NET_CON_GigabitEthernet", "吉比特以太网", "CONCEPT", ["吉比特以太网", "1000BASE"]),
    ("NET_CON_10GigabitEthernet", "10 吉比特以太网", "CONCEPT", ["10 吉比特以太网", "10GE"]),
    ("NET_CON_PPPoE", "以太网上的点对点协议", "CONCEPT", ["PPPoE"]),
    ("NET_ALG_HammingCode", "海明码", "ALGORITHM", ["汉明距离", "最小汉明距离", "海明码"]),
    ("NET_CON_AutoNegotiation", "自动协商", "CONCEPT", ["自动协商"]),
    ("NET_DS_Preamble", "前同步码", "DATASTRUCTURE", ["前同步码", "帧首定界符"]),

    # --- Ch4 Network Layer ---
    ("NET_CON_Forwarding", "分组转发", "CONCEPT", ["转发", "分组转发", "直接交付", "间接交付"]),
    ("NET_CON_Routing", "路由选择", "CONCEPT", ["路由选择"]),
    ("NET_DS_IPDatagram", "IP 数据报", "DATASTRUCTURE", ["IP 数据报", "IP 分组"]),
    ("NET_CON_ClassfulIP", "分类的 IP 地址", "CONCEPT", ["分类的 IP 地址", "A 类地址", "B 类地址", "C 类地址"]),
    ("NET_CON_DottedDecimal", "点分十进制记法", "CONCEPT", ["点分十进制", "点分十进制记法"]),
    ("NET_CON_LoopbackAddr", "环回地址", "CONCEPT", ["环回地址", "127.0.0.1", "本地软件环回测试"]),
    ("NET_DS_ARPCache", "ARP 高速缓存", "DATASTRUCTURE", ["ARP 高速缓存", "ARP 表"]),
    ("NET_CON_ProxyARP", "代理 ARP", "CONCEPT", ["代理 ARP", "免费 ARP"]),
    ("NET_DS_HeaderLen", "首部长度字段", "DATASTRUCTURE", ["首部长度"]),
    ("NET_DS_TotalLen", "总长度字段", "DATASTRUCTURE", ["总长度"]),
    ("NET_DS_Identification", "标识字段", "DATASTRUCTURE", ["标识(identification)"]),
    ("NET_DS_FlagsField", "标志字段", "DATASTRUCTURE", ["标志(flag)"]),
    ("NET_DS_DFBit", "DF 不分片位", "DATASTRUCTURE", ["DF", "不能分片"]),
    ("NET_DS_MFBit", "MF 更多分片位", "DATASTRUCTURE", ["MF", "还有分片"]),
    ("NET_DS_FragmentOffset", "片偏移字段", "DATASTRUCTURE", ["片偏移", "8 个字节为偏移单位"]),
    ("NET_CON_Fragmentation", "IP 数据报分片", "CONCEPT", ["分片", "数据报分片"]),
    ("NET_DS_ProtocolField", "协议字段", "DATASTRUCTURE", ["协议(protocol)字段", "协议字段"]),
    ("NET_ALG_LongestPrefix", "最长前缀匹配", "ALGORITHM", ["最长前缀匹配", "最长匹配"]),
    ("NET_DS_BinaryTrie", "二叉线索树", "DATASTRUCTURE", ["二叉线索"]),
    ("NET_CON_ICMPError", "ICMP 差错报告报文", "CONCEPT", ["ICMP 差错报告报文", "差错报告报文", "终点不可达", "时间超过"]),
    ("NET_CON_ICMPQuery", "ICMP 询问报文", "CONCEPT", ["ICMP 询问报文", "询问报文", "回送请求和回答"]),
    ("NET_CON_AdaptiveRouting", "自适应路由选择", "CONCEPT", ["自适应路由选择", "动态路由选择策略"]),
    ("NET_CON_HierarchicalRouting", "分层次的路由选择协议", "CONCEPT", ["分层次的路由选择协议"]),
    ("NET_ALG_IGP", "内部网关协议", "ALGORITHM", ["内部网关协议", "IGP"]),
    ("NET_ALG_EGP", "外部网关协议", "ALGORITHM", ["外部网关协议", "EGP"]),
    ("NET_DS_DistVectorTable", "距离向量表", "DATASTRUCTURE", ["距离向量"]),
    ("NET_STATE_BadNewsSlow", "坏消息传播得慢", "STATE", ["坏消息传播得慢", "慢收敛", "计数到无穷"]),
    ("NET_ALG_SplitHorizon", "水平分割", "ALGORITHM", ["水平分割", "毒性逆转"]),
    ("NET_ALG_Flooding", "洪泛法", "ALGORITHM", ["洪泛法"]),
    ("NET_DS_LSDB", "链路状态数据库", "DATASTRUCTURE", ["链路状态数据库", "全网的拓扑结构图"]),
    ("NET_CON_OSPFArea", "OSPF 区域", "CONCEPT", ["主干区域", "区域边界路由器", "自治系统边界路由器"]),
    ("NET_DS_HelloPacket", "问候分组", "DATASTRUCTURE", ["问候 (Hello) 分组", "问候分组"]),
    ("NET_HW_BGPSpeaker", "BGP 发言人", "HARDWARE", ["BGP 发言人", "BGP speaker"]),
    ("NET_CON_ASPath", "路径向量", "CONCEPT", ["路径向量", "AS-PATH"]),
    ("NET_DS_BGPMessages", "BGP 四种报文", "DATASTRUCTURE", ["OPEN 报文", "UPDATE 报文", "KEEPALIVE 报文", "NOTIFICATION 报文"]),
    ("NET_HW_RoutingProcessor", "路由选择处理机", "HARDWARE", ["路由选择处理机", "路由选择部分"]),
    ("NET_CON_SwitchFabric", "交换结构", "CONCEPT", ["交换结构", "通过存储器", "通过总线", "通过互连网络"]),
    ("NET_DS_InputPortQueue", "输入端口与输出端口队列", "DATASTRUCTURE", ["输入端口", "输出端口", "分组排队"]),
    ("NET_DS_IPv6BaseHeader", "IPv6 基本首部", "DATASTRUCTURE", ["IPv6 的基本首部", "基本首部", "40 字节"]),
    ("NET_DS_IPv6ExtHeader", "IPv6 扩展首部", "DATASTRUCTURE", ["扩展首部"]),
    ("NET_CON_HopLimit", "跳数限制", "CONCEPT", ["跳数限制"]),
    ("NET_CON_ColonHex", "冒号十六进制记法", "CONCEPT", ["冒号十六进制", "零压缩"]),
    ("NET_CON_Anycast", "任播", "CONCEPT", ["任播"]),
    ("NET_CON_DualStack", "双协议栈", "CONCEPT", ["双协议栈"]),
    ("NET_ALG_ICMPv6", "ICMPv6 协议", "ALGORITHM", ["ICMPv6"]),
    ("NET_ALG_IGMP", "IGMP 网际组管理协议", "ALGORITHM", ["IGMP", "网际组管理协议"]),
    ("NET_CON_MulticastTree", "多播转发树", "CONCEPT", ["多播转发", "反向路径广播", "RPB", "剪枝"]),
    ("NET_CON_VPN", "虚拟专用网", "CONCEPT", ["虚拟专用网", "VPN", "专用地址", "本地地址"]),
    ("NET_CON_NAPT", "网络地址与端口号转换", "CONCEPT", ["NAPT", "装有 NAT 软件的路由器"]),
    ("NET_CON_MPLS", "多协议标记交换", "CONCEPT", ["MPLS", "多协议标记交换", "标记交换路由器", "转发等价类"]),
    ("NET_CON_SDN", "软件定义网络", "CONCEPT", ["软件定义网络", "SDN", "OpenFlow", "流表", "SDN 控制器"]),
    ("NET_CON_IPInIP", "IP 隧道", "CONCEPT", ["IP 隧道", "隧道技术"]),
    ("NET_CON_PrefixMatch", "前缀匹配", "CONCEPT", ["前缀匹配", "网络前缀"]),

    # --- Ch5 Transport Layer ---
    ("NET_CON_ProcessComm", "进程间通信", "CONCEPT", ["应用进程互相通信", "端到端的逻辑通信"]),
    ("NET_CON_MuxDemux", "复用与分用", "CONCEPT", ["分用"]),
    ("NET_CON_WellKnownPort", "熟知端口号", "CONCEPT", ["熟知端口", "系统端口号", "登记端口号", "短暂端口号"]),
    ("NET_DS_UDPHeader", "UDP 首部", "DATASTRUCTURE", ["UDP 的首部格式", "伪首部", "8 个字节"]),
    ("NET_DS_TCPSegment", "TCP 报文段", "DATASTRUCTURE", ["TCP 报文段", "报文段"]),
    ("NET_DS_TCPHeader", "TCP 报文段首部", "DATASTRUCTURE", ["TCP 报文段的首部格式", "20 字节的固定首部"]),
    ("NET_CON_MSS", "最大报文段长度", "CONCEPT", ["最大报文段长度", "MSS"]),
    ("NET_CON_ContinuousARQ", "连续 ARQ 协议", "CONCEPT", ["连续 ARQ 协议", "累积确认"]),
    ("NET_DS_URGFlag", "紧急位 URG", "DATASTRUCTURE", ["紧急 URG", "紧急指针"]),
    ("NET_DS_ACKFlag", "确认位 ACK", "DATASTRUCTURE", ["确认 ACK"]),
    ("NET_DS_PSHFlag", "推送位 PSH", "DATASTRUCTURE", ["推送 PSH"]),
    ("NET_DS_RSTFlag", "复位位 RST", "DATASTRUCTURE", ["复位 RST"]),
    ("NET_DS_SYNFlag", "同步位 SYN", "DATASTRUCTURE", ["同步 SYN", "SYN"]),
    ("NET_DS_FINFlag", "终止位 FIN", "DATASTRUCTURE", ["终止 FIN", "FIN"]),
    ("NET_CON_WindowScale", "窗口扩大选项", "CONCEPT", ["窗口扩大选项", "时间戳选项"]),
    ("NET_ALG_SACK", "选择确认 SACK", "ALGORITHM", ["选择确认", "SACK"]),
    ("NET_CON_Piggybacking", "捎带确认", "CONCEPT", ["捎带确认"]),
    ("NET_CON_RTO", "超时重传时间 RTO", "CONCEPT", ["超时重传时间", "RTO", "加权平均往返时间", "RTTs"]),
    ("NET_ALG_Karn", "Karn 算法", "ALGORITHM", ["Karn 算法"]),
    ("NET_STATE_ZeroWindow", "零窗口死锁", "STATE", ["零窗口", "持续计时器"]),
    ("NET_ALG_Nagle", "Nagle 算法", "ALGORITHM", ["Nagle 算法"]),
    ("NET_STATE_SillyWindow", "糊涂窗口综合症", "STATE", ["糊涂窗口综合症", "接收方糊涂窗口综合症"]),
    ("NET_CON_OpenLoopControl", "开环控制与闭环控制", "CONCEPT", ["开环控制", "闭环控制"]),
    ("NET_CON_AIMD", "加法增大乘法减小", "CONCEPT", ["加法增大", "乘法减小", "AIMD"]),
    ("NET_CON_TripleDupACK", "3 个重复确认", "CONCEPT", ["3 个重复的确认", "三个重复的确认"]),
    ("NET_CON_AQM", "主动队列管理", "CONCEPT", ["主动队列管理", "AQM", "随机早期检测", "RED"]),
    ("NET_STATE_GlobalSync", "全局同步现象", "STATE", ["全局同步", "尾部丢弃"]),
    ("NET_STATE_SYNReceived", "SYN-RCVD 状态", "STATE", ["SYN-RCVD", "SYN-SENT"]),
    ("NET_STATE_Established", "ESTABLISHED 状态", "STATE", ["ESTABLISHED"]),
    ("NET_STATE_CloseWait", "CLOSE-WAIT 状态", "STATE", ["CLOSE-WAIT", "FIN-WAIT-1", "FIN-WAIT-2", "LAST-ACK"]),
    ("NET_CON_2MSL", "最长报文段寿命 2MSL", "CONCEPT", ["2MSL", "最长报文段寿命", "MSL"]),
    ("NET_CON_KeepAliveTimer", "保活计时器", "CONCEPT", ["保活计时器", "时间等待计时器"]),
    ("NET_CON_SlowStartPhase", "慢开始阶段", "CONCEPT", ["慢开始阶段"]),
    ("NET_CON_CongestionAvoidPhase", "拥塞避免阶段", "CONCEPT", ["拥塞避免阶段"]),

    # --- Ch6 Application Layer ---
    ("NET_CON_AuthDNSServer", "权限域名服务器", "CONCEPT", ["权限域名服务器"]),
    ("NET_CON_TFTP", "简单文件传送协议", "ALGORITHM", ["TFTP", "简单文件传送协议"]),
    ("NET_ALG_Telnet", "远程终端协议 TELNET", "ALGORITHM", ["TELNET", "远程终端协议", "网络虚拟终端", "NVT"]),
    ("NET_CON_WWW", "万维网 WWW", "CONCEPT", ["万维网", "WWW"]),
    ("NET_CON_PersistentHTTP", "持续连接与非持续连接", "CONCEPT", ["持续连接", "非持续连接", "流水线方式", "非流水线方式"]),
    ("NET_DS_HTTPRequest", "HTTP 请求报文", "DATASTRUCTURE", ["请求报文", "GET", "POST"]),
    ("NET_DS_HTTPResponse", "HTTP 响应报文", "DATASTRUCTURE", ["响应报文", "状态码"]),
    ("NET_CON_SearchEngine", "搜索引擎", "CONCEPT", ["搜索引擎", "垂直搜索引擎", "全文检索搜索引擎"]),
    ("NET_HW_MailServer", "邮件服务器", "HARDWARE", ["邮件服务器"]),
    ("NET_ALG_Base64", "Base64 编码", "ALGORITHM", ["Base64 编码", "Base64", "Quoted-Printable"]),
    ("NET_CON_Webmail", "基于万维网的电子邮件", "CONCEPT", ["基于万维网的电子邮件"]),
    ("NET_CON_DHCPRelay", "DHCP 中继代理", "CONCEPT", ["DHCP 中继代理", "租用期", "DHCPDISCOVER"]),
    ("NET_CON_SMI", "管理信息结构 SMI", "CONCEPT", ["SMI", "管理信息结构"]),
    ("NET_DS_MIB", "管理信息库 MIB", "DATASTRUCTURE", ["MIB", "管理信息库", "对象命名树"]),
    ("NET_ALG_BER", "基本编码规则 BER", "ALGORITHM", ["ASN.1", "基本编码规则", "BER"]),
    ("NET_CON_SocketAPI", "套接字系统调用", "CONCEPT", ["bind", "listen", "accept", "connect"]),
    ("NET_ALG_BitTorrent", "BitTorrent 协议", "ALGORITHM", ["BitTorrent", "洪流", "追踪器", "最稀有优先"]),
    ("NET_ALG_DHT", "分布式散列表 DHT", "ALGORITHM", ["分布式散列表", "DHT", "Chord"]),
    ("NET_CON_HTTPMethod", "HTTP 请求方法", "CONCEPT", ["HEAD", "PUT", "DELETE"]),
    ("NET_CON_HTTPStatus", "HTTP 状态码", "CONCEPT", ["200 OK", "404 Not Found", "301"]),

    # --- Ch7 Network Security ---
    ("NET_STATE_PassiveAttack", "被动攻击与截获", "STATE", ["被动攻击", "截获", "流量分析"]),
    ("NET_STATE_ActiveAttack", "主动攻击与篡改", "STATE", ["主动攻击", "篡改", "恶意程序"]),
    ("NET_STATE_DoS", "拒绝服务攻击 DoS", "STATE", ["拒绝服务", "DoS", "分布式拒绝服务", "DDoS"]),
    ("NET_STATE_MITM", "中间人攻击", "STATE", ["中间人攻击"]),
    ("NET_CON_Confidentiality", "保密性", "CONCEPT", ["保密性"]),
    ("NET_CON_Integrity", "报文完整性", "CONCEPT", ["报文完整性", "实体鉴别", "不可否认性"]),
    ("NET_ALG_DES", "数据加密标准 DES", "ALGORITHM", ["DES", "3DES", "三重 DES"]),
    ("NET_ALG_AES", "高级加密标准 AES", "ALGORITHM", ["AES", "高级加密标准"]),
    ("NET_ALG_AsymRSA", "RSA 公钥密码算法", "ALGORITHM", ["RSA 算法", "RSA 公钥"]),
    ("NET_ALG_MD5", "MD5 报文摘要算法", "ALGORITHM", ["MD5", "报文摘要"]),
    ("NET_ALG_SHA1", "SHA-1 安全散列算法", "ALGORITHM", ["SHA-1", "SHA"]),
    ("NET_ALG_PGP", "PGP 电子邮件加密", "ALGORITHM", ["PGP"]),
    ("NET_DS_SecurityAssoc", "安全关联 SA", "DATASTRUCTURE", ["安全关联", "SA", "安全参数索引", "SPI"]),
    ("NET_CON_TransportMode", "IPsec 运输模式", "CONCEPT", ["运输模式"]),
    ("NET_ALG_IKE", "互联网密钥交换 IKE", "ALGORITHM", ["互联网密钥交换", "IKE"]),
    ("NET_ALG_SSL", "SSL/TLS 安全套接字层", "ALGORITHM", ["SSL", "TLS", "HTTPS"]),
    ("NET_CON_PacketFilter", "分组过滤路由器", "CONCEPT", ["分组过滤路由器", "应用网关"]),
    ("NET_HW_IDS", "入侵检测系统 IDS", "HARDWARE", ["入侵检测系统", "IDS"]),
    ("NET_CON_DigitalEnvelope", "数字信封", "CONCEPT", ["数字信封"]),
    ("NET_CON_SessionKey", "会话密钥", "CONCEPT", ["会话密钥"]),

    # --- Ch8 Audio/Video Multimedia ---
    ("NET_CON_StreamingMedia", "流式存储音频/视频", "CONCEPT", ["流式存储音频/视频", "边下载边播放"]),
    ("NET_CON_Jitter", "时延抖动", "STATE", ["时延抖动", "抖动", "消除时延抖动"]),
    ("NET_DS_PlayoutBuffer", "播放缓存", "DATASTRUCTURE", ["缓存", "播放时延"]),
    ("NET_ALG_RTSP", "实时流式协议 RTSP", "ALGORITHM", ["RTSP", "实时流式协议", "媒体服务器"]),
    ("NET_CON_VoIP", "IP 电话", "CONCEPT", ["IP 电话", "VoIP"]),
    ("NET_ALG_RTP", "实时运输协议 RTP", "ALGORITHM", ["RTP", "实时运输协议", "RTP 分组"]),
    ("NET_ALG_RTCP", "实时运输控制协议 RTCP", "ALGORITHM", ["RTCP", "实时运输控制协议"]),
    ("NET_ALG_H323", "H.323 标准", "ALGORITHM", ["H.323"]),
    ("NET_ALG_SIP", "会话发起协议 SIP", "ALGORITHM", ["SIP", "会话发起协议"]),
    ("NET_CON_QoS", "服务质量 QoS", "CONCEPT", ["服务质量", "QoS"]),
    ("NET_ALG_WFQ", "加权公平排队 WFQ", "ALGORITHM", ["加权公平排队", "WFQ", "先进先出", "FIFO", "优先级排队"]),
    ("NET_ALG_LeakyBucket", "漏桶与令牌桶管制", "ALGORITHM", ["漏桶", "令牌桶"]),
    ("NET_CON_IntServ", "综合服务 IntServ 与 RSVP", "CONCEPT", ["综合服务", "IntServ", "资源预留协议", "RSVP"]),
    ("NET_CON_DiffServ", "区分服务 DiffServ", "CONCEPT", ["区分服务", "DiffServ", "DS 字段", "每跳行为", "PHB"]),

    # --- Ch9 Wireless & Mobile Networks ---
    ("NET_DS_SSID", "服务集标识符 SSID", "DATASTRUCTURE", ["SSID", "服务集标识符"]),
    ("NET_CON_Portal", "门户与漫游", "CONCEPT", ["门户", "漫游", "关联"]),
    ("NET_CON_SIFS", "短帧间间隔 SIFS", "CONCEPT", ["SIFS", "DIFS", "PIFS", "短帧间间隔", "分布协调功能帧间间隔"]),
    ("NET_CON_VirtualCS", "虚拟载波监听与 NAV", "CONCEPT", ["虚拟载波监听", "网络分配向量", "NAV"]),
    ("NET_DS_80211Frame", "802.11 MAC 帧格式", "DATASTRUCTURE", ["802.11 数据帧的地址", "去往 AP", "来自 AP"]),
    ("NET_CON_Bluetooth", "蓝牙技术", "CONCEPT", ["蓝牙", "802.15.1", "ZigBee"]),
    ("NET_HW_BaseStation", "蜂窝基站", "HARDWARE", ["基站", "802.16 基站", "移动站"]),
    ("NET_CON_Handover", "越区切换", "CONCEPT", ["切换", "LTE", "4G"]),
    ("NET_CON_HomeAgent", "归属代理与外地代理", "CONCEPT", ["归属代理", "外地代理", "永久地址", "转交地址", "三角路由选择"]),

    # --- Additional High-Value 408 & Curriculum Concepts ---
    ("NET_CON_PointToPointProtocol", "PPP 链路", "CONCEPT", ["点对点链路"]),
    ("NET_CON_BroadcastNetwork", "广播网络", "CONCEPT", ["广播网络"]),
    ("NET_CON_LoopbackInterface", "环回接口", "CONCEPT", ["环回接口"]),
    ("NET_CON_PrivateAddress", "私有 IP 地址", "CONCEPT", ["私有地址", "私有 IP"]),
    ("NET_CON_NATTable", "NAT 转换表", "DATASTRUCTURE", ["NAT 表", "转换表"]),
    ("NET_CON_DefaultGateway", "默认网关", "CONCEPT", ["默认网关", "缺省网关"]),
    ("NET_CON_SubnetBroadcast", "直接广播地址", "CONCEPT", ["直接广播", "受限广播"]),
    ("NET_CON_ICMPRedirect", "ICMP 重定向", "CONCEPT", ["改变路由", "ICMP 重定向"]),
    ("NET_CON_ICMPTimeExceeded", "ICMP 时间超过", "CONCEPT", ["时间超过报文", "TTL 为 0"]),
    ("NET_CON_PathMTU", "路径 MTU", "CONCEPT", ["路径 MTU", "PMTU"]),
    ("NET_CON_CIDRBlock", "CIDR 地址块", "CONCEPT", ["地址块", "CIDR 地址块"]),
    ("NET_CON_RouteAggregation", "路由汇聚", "CONCEPT", ["路由汇聚"]),
    ("NET_CON_AutonomousSystemNumber", "自治系统号", "CONCEPT", ["自治系统号", "ASN"]),
    ("NET_CON_DirectDelivery", "直接交付", "CONCEPT", ["直接交付"]),
    ("NET_CON_IndirectDelivery", "间接交付", "CONCEPT", ["间接交付"]),
    ("NET_CON_RouteTableLookup", "路由表查找", "CONCEPT", ["查表", "查找转发表"]),
    ("NET_CON_LinkStatePacket", "链路状态分组", "DATASTRUCTURE", ["LSP", "链路状态通告", "LSA"]),
    ("NET_CON_BGPRoute", "BGP 路由", "CONCEPT", ["BGP 路由"]),
    ("NET_CON_IPv6Transition", "IPv6 过渡技术", "CONCEPT", ["过渡技术", "6to4"]),
    ("NET_CON_FlowLabel", "流标号", "DATASTRUCTURE", ["流标号", "通信量类"]),
    ("NET_CON_NextHeader", "下一个首部", "DATASTRUCTURE", ["下一个首部", "逐跳选项"]),
    ("NET_CON_SocketPair", "套接字对", "CONCEPT", ["四元组", "五元组"]),
    ("NET_CON_ThreeWayHandshakeSyn", "SYN 报文段", "DATASTRUCTURE", ["SYN=1", "SYN 报文段"]),
    ("NET_CON_ThreeWayHandshakeAck", "SYN+ACK 报文段", "DATASTRUCTURE", ["SYN+ACK", "ACK=1"]),
    ("NET_CON_FourWayTeardownFin", "FIN 报文段", "DATASTRUCTURE", ["FIN=1", "FIN 报文段"]),
    ("NET_CON_CumulativeAck", "累积确认", "CONCEPT", ["累积确认机制"]),
    ("NET_CON_SlidingWindowFlowControl", "滑动窗口流量控制", "CONCEPT", ["利用滑动窗口进行流量控制"]),
    ("NET_CON_CongestionWindowCwnd", "拥塞窗口 cwnd", "DATASTRUCTURE", ["cwnd"]),
    ("NET_CON_ReceiveWindowRwnd", "接收窗口 rwnd", "DATASTRUCTURE", ["rwnd"]),
    ("NET_CON_SsthreshThreshold", "门限值 ssthresh", "DATASTRUCTURE", ["门限值"]),
    ("NET_CON_FastRetransmitDupAck", "快重传机制", "CONCEPT", ["快重传机制"]),
    ("NET_CON_FastRecoveryWindow", "快恢复机制", "CONCEPT", ["快恢复机制"]),
    ("NET_CON_TimeWaitTimer", "时间等待计时器", "CONCEPT", ["时间等待", "TIME-WAIT 状态"]),
    ("NET_CON_RetransmissionTimer", "重传计时器", "CONCEPT", ["重传计时器"]),
    ("NET_CON_PersistTimer", "持续计时器", "CONCEPT", ["持续计时器"]),
    ("NET_CON_KeepaliveTimer", "保活计时", "CONCEPT", ["保活计时"]),
    ("NET_CON_DNSDomainName", "分层次的域名", "CONCEPT", ["分层次的域名"]),
    ("NET_CON_RootDNSServer", "根域名", "CONCEPT", ["根域名"]),
    ("NET_CON_DNSRecord", "DNS 资源记录", "DATASTRUCTURE", ["资源记录", "A 记录", "CNAME", "MX 记录"]),
    ("NET_CON_DNSQuery", "DNS 查询报文", "DATASTRUCTURE", ["DNS 报文", "DNS 查询"]),
    ("NET_CON_FTPActiveMode", "FTP 主动模式", "CONCEPT", ["PORT 模式", "主动模式"]),
    ("NET_CON_FTPPassiveMode", "FTP 被动模式", "CONCEPT", ["PASV 模式", "被动模式"]),
    ("NET_CON_HTTP10", "HTTP/1.0", "CONCEPT", ["HTTP/1.0"]),
    ("NET_CON_HTTP11", "HTTP/1.1", "CONCEPT", ["HTTP/1.1"]),
    ("NET_CON_HTTP20", "HTTP/2", "CONCEPT", ["HTTP/2"]),
    ("NET_CON_WebCache", "万维网缓存", "CONCEPT", ["万维网缓存", "Web 缓存"]),
    ("NET_CON_ProxyServer", "代理缓存", "HARDWARE", ["代理缓存"]),
    ("NET_CON_ConditionalGET", "条件 GET", "CONCEPT", ["If-Modified-Since", "条件 GET"]),
    ("NET_CON_UserAgent", "用户代理", "CONCEPT", ["用户代理", "UA"]),
    ("NET_CON_MailGateway", "邮件网关", "HARDWARE", ["邮件网关"]),
    ("NET_CON_SMTPExt", "扩展的 SMTP", "CONCEPT", ["ESMTP"]),
    ("NET_CON_POP3Protocol", "POP3 邮局协议", "ALGORITHM", ["邮局协议"]),
    ("NET_CON_IMAPProtocol", "IMAP 报文存取协议", "ALGORITHM", ["网际报文存取协议"]),
    ("NET_CON_MIMEHeader", "MIME 首部", "DATASTRUCTURE", ["Content-Type", "MIME-Version"]),
    ("NET_CON_DHCPDiscover", "DHCP 发现报文", "DATASTRUCTURE", ["DHCPDISCOVER 报文"]),
    ("NET_CON_DHCPOffer", "DHCP 提供报文", "DATASTRUCTURE", ["DHCPOFFER"]),
    ("NET_CON_DHCPRequest", "DHCP 请求报文", "DATASTRUCTURE", ["DHCPREQUEST"]),
    ("NET_CON_DHCPAck", "DHCP 确认报文", "DATASTRUCTURE", ["DHCPACK"]),
    ("NET_CON_SNMPManager", "SNMP 管理站", "HARDWARE", ["管理站", "管理进程"]),
    ("NET_CON_SNMPAgent", "SNMP 代理进程", "CONCEPT", ["代理进程", "SNMP 代理"]),
    ("NET_CON_SNMPTrap", "SNMP 陷阱", "DATASTRUCTURE", ["Trap", "陷阱报文"]),
    ("NET_CON_P2PFileShare", "P2P 文件共享", "CONCEPT", ["对等方", "文件分发"]),
    ("NET_CON_Torrent", "种子文件", "DATASTRUCTURE", ["种子文件", ".torrent"]),
    ("NET_CON_SymmetricCipher", "传统密码", "CONCEPT", ["传统密码", "对称加密"]),
    ("NET_CON_AsymmetricCipher", "非对称密码", "CONCEPT", ["非对称加密"]),
    ("NET_CON_PlaintextMsg", "加密算法", "ALGORITHM", ["加密算法", "解密算法"]),
    ("NET_CON_CipherBlock", "分组密码与流密码", "CONCEPT", ["分组密码", "序列密码"]),
    ("NET_CON_CBCMode", "密码分组链接 CBC", "ALGORITHM", ["CBC", "密文分组链接"]),
    ("NET_CON_PublicKeyInfrastructure", "证书机构", "CONCEPT", ["认证机构", "根 CA"]),
    ("NET_CON_DigitalCert", "数字证书", "DATASTRUCTURE", ["数字证书", "安全证书"]),
    ("NET_CON_KerberosAS", "鉴别服务器 AS", "HARDWARE", ["鉴别服务器", "AS"]),
    ("NET_CON_KerberosTGS", "票据授予服务器 TGS", "HARDWARE", ["票据授予服务器", "TGS", "票据 Ticket"]),
    ("NET_CON_IPsecAH", "IPsec AH 鉴别首部", "DATASTRUCTURE", ["AH 协议", "鉴别首部"]),
    ("NET_CON_IPsecESP", "IPsec ESP 封装安全有效载荷", "DATASTRUCTURE", ["ESP 协议", "封装安全有效载荷"]),
    ("NET_CON_IPsecTunnelMode", "IPsec 隧道模式", "CONCEPT", ["安全网关", "IPsec 隧道"]),
    ("NET_CON_TLSHandshake", "TLS 握手协议", "ALGORITHM", ["TLS 握手", "SSL 握手"]),
    ("NET_CON_TLSRecord", "TLS 记录协议", "ALGORITHM", ["TLS 记录", "SSL 记录"]),
    ("NET_CON_FirewallStateful", "状态检测防火墙", "HARDWARE", ["状态检测", "状态防火墙"]),
    ("NET_CON_DMZ", "非军事化区 DMZ", "CONCEPT", ["DMZ", "非军事化区"]),
    ("NET_CON_PacketFilterRouter", "包过滤", "CONCEPT", ["包过滤", "访问控制列表", "ACL"]),
    ("NET_CON_RealTimeAudio", "实时音频/视频", "CONCEPT", ["实时交互音频", "IP 电话通信"]),
    ("NET_CON_PlayoutDelay", "播放时延", "CONCEPT", ["恒定播放时延"]),
    ("NET_CON_PacketLossRate", "分组丢失率", "CONCEPT", ["分组丢失率"]),
    ("NET_CON_RTSPMethod", "RTSP 方法", "CONCEPT", ["DESCRIBE", "SETUP", "PLAY", "PAUSE", "TEARDOWN"]),
    ("NET_CON_RTPHeader", "RTP 首部", "DATASTRUCTURE", ["RTP 首部", "时间戳字段", "有效载荷类型"]),
    ("NET_CON_RTCPReport", "RTCP 报告报文", "DATASTRUCTURE", ["接收端报告", "发送端报告", "SR", "RR"]),
    ("NET_CON_SIPMessage", "SIP 请求与响应", "DATASTRUCTURE", ["INVITE", "ACK", "BYE", "SIP 报文"]),
    ("NET_CON_FIFOQueue", "先进先出排队 FIFO", "ALGORITHM", ["先进先出排队"]),
    ("NET_CON_PriorityQueue", "优先级排队 PQ", "ALGORITHM", ["优先级排队"]),
    ("NET_CON_TokenBucket", "令牌桶算法", "ALGORITHM", ["令牌桶", "令牌产生速率"]),
    ("NET_CON_TrafficPolicing", "流量管制与整形", "CONCEPT", ["流量管制", "流量整形"]),
    ("NET_CON_RSVPProtocol", "资源预留协议 RSVP", "ALGORITHM", ["RSVP", "资源预留"]),
    ("NET_CON_ExpeditedForwarding", "加速转发 EF", "CONCEPT", ["加速转发", "EF"]),
    ("NET_CON_AssuredForwarding", "保证转发 AF", "CONCEPT", ["保证转发", "AF"]),
    ("NET_CON_WLANArchitecture", "WLAN 体系结构", "CONCEPT", ["基本服务集", "分配系统", "DS"]),
    ("NET_CON_80211DCF", "分布协调功能 DCF", "ALGORITHM", ["DCF", "分布协调功能"]),
    ("NET_CON_80211PCF", "点协调功能 PCF", "ALGORITHM", ["PCF", "点协调功能"]),
    ("NET_CON_DIFSInterval", "DIFS 帧间间隔", "CONCEPT", ["DIFS"]),
    ("NET_CON_PIFSInterval", "PIFS 帧间间隔", "CONCEPT", ["PIFS"]),
    ("NET_CON_RTSCTSMechanism", "RTS 门限", "CONCEPT", ["RTS 门限", "预约信道"]),
    ("NET_CON_80211ManagementFrame", "802.11 管理帧", "DATASTRUCTURE", ["管理帧", "信标帧", "Beacon"]),
    ("NET_CON_80211ControlFrame", "802.11 控制帧", "DATASTRUCTURE", ["控制帧", "确认帧 ACK"]),
    ("NET_CON_80211DataFrame", "802.11 数据帧", "DATASTRUCTURE", ["数据帧", "分段帧"]),
    ("NET_CON_CellularNetwork", "蜂窝网络", "CONCEPT", ["小区", "蜂窝", "基站子系统"]),
    ("NET_CON_FDD", "频分双工 FDD", "CONCEPT", ["FDD", "频分双工"]),
    ("NET_CON_TDD", "时分双工 TDD", "CONCEPT", ["TDD", "时分双工"]),
    ("NET_CON_MobileStation", "移动站 MS", "HARDWARE", ["移动站", "移动终端", "MS"]),
    ("NET_CON_MobileIPv4", "移动 IPv4", "CONCEPT", ["移动 IP", "移动 IPv4"]),
    ("NET_CON_HomeNetwork", "归属网络", "CONCEPT", ["归属网络", "家乡网络"]),
    ("NET_CON_ForeignNetwork", "外地网络", "CONCEPT", ["外地网络", "被访网络"]),
    ("NET_CON_CareOfAddress", "转交地址 COA", "DATASTRUCTURE", ["转交地址", "COA"]),
    ("NET_CON_TriangleRouting", "三角路由问题", "STATE", ["三角路由", "间接路由选择"]),
    ("NET_CON_DirectMobileRouting", "直接移动路由", "CONCEPT", ["直接路由选择", "直接路由"]),
    ("NET_CON_AgentAdvertisement", "代理通告", "DATASTRUCTURE", ["代理通告", "代理请求"]),
    ("NET_CON_RegistrationRequest", "注册请求", "DATASTRUCTURE", ["注册请求", "注册应答"]),
]

print(f"Total new candidates to evaluate: {len(new_candidates)}")

# Test matching in corpus
valid_new = []
seen_ids = {c["id"] for c in existing}
seen_aliases = {}
for c in existing:
    for a in (c["name"], *c["aliases"]):
        seen_aliases[a] = c["id"]

dropped_hits_zero = 0
dropped_ambiguous = 0

for cid, name, ctype, aliases in new_candidates:
    if cid in seen_ids:
        continue
    # Filter aliases to only those appearing in full_text and not conflicting
    matched_aliases = []
    # Check name
    all_candidate_aliases = [name] + [a for a in aliases if a != name]
    valid_aliases_for_concept = []
    for a in all_candidate_aliases:
        if a in seen_aliases:
            # Conflict with an already registered alias
            continue
        if full_text.count(a) > 0:
            valid_aliases_for_concept.append(a)
    
    if not valid_aliases_for_concept:
        dropped_hits_zero += 1
        continue
    
    # Ensure name is in aliases or pick the best name
    primary_name = valid_aliases_for_concept[0] if name not in valid_aliases_for_concept else name
    other_aliases = [a for a in valid_aliases_for_concept if a != primary_name]
    
    # Register aliases
    for a in [primary_name] + other_aliases:
        seen_aliases[a] = cid
    seen_ids.add(cid)
    
    valid_new.append({
        "id": cid,
        "name": primary_name,
        "type": ctype,
        "aliases": other_aliases
    })

print(f"Valid new concepts matched in corpus: {len(valid_new)}")
print(f"Total combined concepts: {len(existing) + len(valid_new)}")
print(f"Dropped due to zero hits: {dropped_hits_zero}, ambiguous: {dropped_ambiguous}")

# Let's check distribution
combined = existing + valid_new
type_counts = Counter(c["type"] for c in combined)
print("Type distribution:", dict(type_counts))

# Save updated seed concepts
SEED_PATH.write_text(json.dumps(combined, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"Successfully wrote {len(combined)} concepts to {SEED_PATH}")
