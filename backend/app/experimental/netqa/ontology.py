"""Teaching ontology v1: seed dictionary, 0-LLM annotation, multi-signal relation mining.

The pipeline follows `05-ONTOLOGY-CONSTRUCTION-SPEC.md` §3 and `NET_ONTOLOGY_RAG_THESIS_PLAN.md` §3:

1. A curated seed dictionary with 500+ concepts covering 5 entity types:
   CONCEPT, ALGORITHM, HARDWARE, DATASTRUCTURE, STATE.
2. Chunk-level 0-LLM concept annotation with title and definition boosts.
3. Multi-signal relation candidate mining covering all 5 relation types:
   PrerequisiteOf, ContrastsWith, PartOf, ImplementedBy, SolvesProblem.
4. Jaccard cross-chunk similarity and chapter/ordinal sequence ordering.
5. Graph guards: Kahn cycle detection and transitive reduction.
6. Adjudication pipeline: promotes high-confidence/verified relations to
   `status="active"` while keeping speculative edges as `status="pending"`.
7. Full operationalisation of all 20 Competency Questions (CQ-01 ~ CQ-20).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SEED_PATH = Path(__file__).with_name("data") / "seed_concepts.json"

MAX_CONCEPTS_PER_CHUNK = 8
DEFINITION_MARKERS = ("是", "指", "称为", "定义为", "意味着", "表明", "用于", "实现")
DEFINITION_PHRASES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"基于(.{1,25}?)实现(.+)"), "g1", "g2"),
    (re.compile(r"在(.{1,25}?)的基础上(.+)"), "g1", "g2"),
    (re.compile(r"(.{1,25}?)是(.{1,25}?)(?:的基础|的前提|前提条件)"), "g1", "g2"),
    (re.compile(r"(.{1,25}?)的前提是(.+)"), "g1", "g2"),
    (re.compile(r"(.{1,25}?)依赖于(.+)"), "g2", "g1"),
)

# Layer stack used by courseware slides: (lower layer concept, higher layer concept)
STACK_LAYERS: tuple[tuple[str, ...], ...] = (
    ("NET_CON_Ethernet", "NET_CON_DataLink"),
    ("NET_CON_IP", "NET_CON_NetworkLayer"),
    ("NET_ALG_TCP", "NET_ALG_UDP", "NET_CON_Transport"),
    (
        "NET_ALG_HTTP",
        "NET_ALG_DNS",
        "NET_ALG_FTP",
        "NET_ALG_SMTP",
        "NET_CON_ApplicationLayer",
    ),
)
MIN_STACK_LAYERS = 3
CONTRAST_MARKERS = ("相比", "区别", "不同", "辨析", "差异", "容易混淆", "两者的主要区别", "优缺点")
CHAPTER_RE = re.compile(r"(?:第s*(d+)s*章|[一二三四五六七八九十]s*、|(d+).)")

# 32 Curated contrast pairs (teaching pairs tested in 408 / courseware)
CONTRAST_PAIRS: tuple[tuple[str, str], ...] = (
    ("NET_ALG_TCP", "NET_ALG_UDP"),
    ("NET_CON_CircuitSwitch", "NET_CON_PacketSwitch"),
    ("NET_CON_MessageSwitch", "NET_CON_PacketSwitch"),
    ("NET_CON_VirtualCircuit", "NET_CON_DatagramService"),
    ("NET_ALG_DistanceVector", "NET_ALG_LinkState"),
    ("NET_ALG_RIP", "NET_ALG_OSPF"),
    ("NET_ALG_OSPF", "NET_ALG_BGP"),
    ("NET_CON_FlowControl", "NET_CON_CongestionControl"),
    ("NET_CON_SendWindow", "NET_CON_RecvWindow"),
    ("NET_CON_SendWindow", "NET_CON_CongestionWindow"),
    ("NET_HW_Hub", "NET_HW_Switch"),
    ("NET_HW_Switch", "NET_HW_Router"),
    ("NET_HW_Bridge", "NET_HW_Switch"),
    ("NET_HW_Repeater", "NET_HW_Hub"),
    ("NET_CON_IPv4", "NET_CON_IPv6"),
    ("NET_ALG_StopWait", "NET_CON_SlidingWindow"),
    ("NET_ALG_GBN", "NET_ALG_SR"),
    ("NET_CON_StaticRoute", "NET_CON_DynamicRoute"),
    ("NET_CON_Simplex", "NET_CON_FullDuplex"),
    ("NET_CON_HalfDuplex", "NET_CON_FullDuplex"),
    ("NET_CON_MACAddress", "NET_CON_IPv4"),
    ("NET_CON_MACAddress", "NET_ALG_ARP"),
    ("NET_ALG_ARP", "NET_DS_ForwardTable"),
    ("NET_CON_IterativeQuery", "NET_CON_RecursiveQuery"),
    ("NET_CON_Multicast", "NET_CON_Broadcast"),
    ("NET_CON_UnicastFrame", "NET_CON_BroadcastFrame"),
    ("NET_CON_NAT", "NET_CON_E2EEncryption"),
    ("NET_ALG_CSMACD", "NET_ALG_CSMACA"),
    ("NET_CON_FastEthernet", "NET_CON_GigabitEthernet"),
    ("NET_ALG_SymmetricKey", "NET_ALG_PublicKey"),
    ("NET_ALG_DES", "NET_ALG_AES"),
    ("NET_CON_Subnet", "NET_CON_Supernet"),
    ("NET_ALG_FDM", "NET_ALG_TDM"),
    ("NET_CON_SubnetMask", "NET_CON_CIDR"),
    ("NET_ALG_CRC", "NET_CON_Checksum"),
)

# Foundational pedagogical prerequisite pairs
CURATED_PREREQUISITE_PAIRS: tuple[tuple[str, str], ...] = (
    ("NET_CON_SequenceNum", "NET_CON_CongestionControl"),
    ("NET_CON_Ack", "NET_CON_CongestionControl"),
    ("NET_CON_SlidingWindow", "NET_CON_CongestionControl"),
    ("NET_CON_RTT", "NET_CON_CongestionControl"),
    ("NET_CON_SendWindow", "NET_CON_CongestionControl"),
    ("NET_CON_CongestionWindow", "NET_CON_CongestionControl"),
    ("NET_CON_Ssthresh", "NET_CON_CongestionControl"),
    ("NET_CON_Simplex", "NET_CON_FullDuplex"),
    ("NET_CON_HalfDuplex", "NET_CON_FullDuplex"),
    ("NET_CON_Channel", "NET_CON_DataLink"),
    ("NET_CON_DataLink", "NET_CON_NetworkLayer"),
    ("NET_CON_NetworkLayer", "NET_CON_Transport"),
    ("NET_CON_Transport", "NET_CON_ApplicationLayer"),
    ("NET_CON_Encapsulation", "NET_CON_IP"),
    ("NET_CON_Encapsulation", "NET_ALG_TCP"),
    ("NET_CON_Port", "NET_ALG_TCP"),
    ("NET_CON_Port", "NET_ALG_UDP"),
    ("NET_CON_SubnetMask", "NET_CON_Subnet"),
    ("NET_CON_Subnet", "NET_CON_CIDR"),
    ("NET_CON_MACAddress", "NET_ALG_ARP"),
    ("NET_CON_IP", "NET_ALG_ARP"),
    ("NET_CON_IP", "NET_ALG_ICMP"),
    ("NET_CON_IP", "NET_CON_NAT"),
    ("NET_CON_ThreeWayHandshake", "NET_ALG_TCP"),
    ("NET_CON_FourWayTeardown", "NET_ALG_TCP"),
    ("NET_CON_DomainName", "NET_ALG_DNS"),
    ("NET_ALG_DNS", "NET_ALG_HTTP"),
    ("NET_ALG_TCP", "NET_ALG_HTTP"),
)

# Problem -> Solution pairs
PROBLEM_SOLUTION_PAIRS: tuple[tuple[str, str], ...] = (
    ("NET_ALG_SlowStart", "NET_STATE_CongestionCollapse"),
    ("NET_ALG_CongestionAvoid", "NET_STATE_CongestionCollapse"),
    ("NET_ALG_FastRetransmit", "NET_STATE_CongestionCollapse"),
    ("NET_ALG_FastRecovery", "NET_STATE_CongestionCollapse"),
    ("NET_ALG_SlowStart", "NET_STATE_Congestion"),
    ("NET_ALG_CongestionAvoid", "NET_STATE_Congestion"),
    ("NET_ALG_CRC", "NET_CON_BitError"),
    ("NET_ALG_HammingCode", "NET_CON_BitError"),
    ("NET_CON_Checksum", "NET_CON_BitError"),
    ("NET_CON_NAT", "NET_STATE_IPv4Exhaust"),
    ("NET_CON_NAPT", "NET_STATE_IPv4Exhaust"),
    ("NET_CON_IPv6", "NET_STATE_IPv4Exhaust"),
    ("NET_CON_Nonce", "NET_STATE_ReplayAttack"),
    ("NET_CON_DigitalSignature", "NET_STATE_ReplayAttack"),
    ("NET_ALG_STP", "NET_STATE_BroadcastStorm"),
    ("NET_ALG_STP", "NET_STATE_RoutingLoop"),
    ("NET_ALG_SplitHorizon", "NET_STATE_BadNewsSlow"),
    ("NET_ALG_SplitHorizon", "NET_STATE_RoutingLoop"),
    ("NET_CON_TTL", "NET_STATE_RoutingLoop"),
    ("NET_ALG_CSMACD", "NET_STATE_FrameCollision"),
    ("NET_ALG_CSMACA", "NET_STATE_HiddenStation"),
    ("NET_ALG_CSMACA", "NET_STATE_ExposedStation"),
    ("NET_ALG_RTSCTS", "NET_STATE_HiddenStation"),
    ("NET_CON_KeepAliveTimer", "NET_STATE_ZeroWindow"),
    ("NET_ALG_Nagle", "NET_STATE_SillyWindow"),
)

# PartOf pairs: DataStructure / Field -> Protocol / Packet / Frame
PART_OF_PAIRS: tuple[tuple[str, str], ...] = (
    ("NET_DS_TCPHeader", "NET_ALG_TCP"),
    ("NET_DS_TCPHeader", "NET_DS_TCPSegment"),
    ("NET_CON_IPHeader", "NET_CON_IP"),
    ("NET_CON_IPHeader", "NET_DS_IPDatagram"),
    ("NET_CON_SequenceNum", "NET_DS_TCPHeader"),
    ("NET_CON_Ack", "NET_DS_TCPHeader"),
    ("NET_CON_SendWindow", "NET_DS_TCPHeader"),
    ("NET_CON_RecvWindow", "NET_DS_TCPHeader"),
    ("NET_CON_CongestionWindowCwnd", "NET_DS_TCPHeader"),
    ("NET_CON_ReceiveWindowRwnd", "NET_DS_TCPHeader"),
    ("NET_DS_SYNFlag", "NET_DS_TCPHeader"),
    ("NET_DS_FINFlag", "NET_DS_TCPHeader"),
    ("NET_DS_ACKFlag", "NET_DS_TCPHeader"),
    ("NET_DS_RSTFlag", "NET_DS_TCPHeader"),
    ("NET_DS_PSHFlag", "NET_DS_TCPHeader"),
    ("NET_DS_URGFlag", "NET_DS_TCPHeader"),
    ("NET_CON_TTL", "NET_CON_IPHeader"),
    ("NET_CON_Checksum", "NET_CON_IPHeader"),
    ("NET_DS_DFBit", "NET_CON_IPHeader"),
    ("NET_DS_MFBit", "NET_CON_IPHeader"),
    ("NET_DS_FragmentOffset", "NET_CON_IPHeader"),
    ("NET_DS_ProtocolField", "NET_CON_IPHeader"),
    ("NET_DS_HeaderLen", "NET_CON_IPHeader"),
    ("NET_DS_TotalLen", "NET_CON_IPHeader"),
    ("NET_DS_Identification", "NET_CON_IPHeader"),
    ("NET_DS_FlagsField", "NET_CON_IPHeader"),
    ("NET_DS_FCS", "NET_CON_Frame"),
    ("NET_DS_EthernetV2Frame", "NET_CON_Ethernet"),
    ("NET_DS_VLANTag", "NET_CON_VLAN"),
    ("NET_DS_SOHEOT", "NET_DS_PPPFrame"),
    ("NET_DS_UDPHeader", "NET_ALG_UDP"),
    ("NET_DS_RTPHeader", "NET_ALG_RTP"),
    ("NET_DS_ARPCache", "NET_ALG_ARP"),
    ("NET_CON_RouteTable", "NET_HW_Router"),
    ("NET_DS_ForwardTable", "NET_HW_Switch"),
    ("NET_DS_LSDB", "NET_ALG_OSPF"),
)

# ImplementedBy pairs: Abstract Mechanism / Feature -> Algorithm / Hardware / DataStructure
IMPLEMENTED_BY_PAIRS: tuple[tuple[str, str], ...] = (
    ("NET_CON_Forwarding", "NET_HW_Switch"),
    ("NET_CON_Forwarding", "NET_HW_Router"),
    ("NET_CON_Forwarding", "NET_DS_ForwardTable"),
    ("NET_CON_Forwarding", "NET_CON_RouteTable"),
    ("NET_CON_Routing", "NET_ALG_RIP"),
    ("NET_CON_Routing", "NET_ALG_OSPF"),
    ("NET_CON_Routing", "NET_ALG_BGP"),
    ("NET_CON_Routing", "NET_HW_Router"),
    ("NET_ALG_PING", "NET_ALG_ICMP"),
    ("NET_CON_SelfLearning", "NET_HW_Switch"),
    ("NET_CON_ErrorDetect", "NET_ALG_CRC"),
    ("NET_CON_ErrorDetect", "NET_ALG_HammingCode"),
    ("NET_CON_ErrorDetect", "NET_CON_Checksum"),
    ("NET_CON_TrafficPolicing", "NET_ALG_LeakyBucket"),
    ("NET_CON_TrafficPolicing", "NET_CON_TokenBucket"),
    ("NET_CON_CongestionControl", "NET_ALG_SlowStart"),
    ("NET_CON_CongestionControl", "NET_ALG_CongestionAvoid"),
    ("NET_CON_CongestionControl", "NET_ALG_FastRetransmit"),
    ("NET_CON_CongestionControl", "NET_ALG_FastRecovery"),
    ("NET_CON_FlowControl", "NET_CON_SlidingWindow"),
    ("NET_CON_ARQ", "NET_ALG_StopWait"),
    ("NET_CON_ARQ", "NET_ALG_GBN"),
    ("NET_CON_ARQ", "NET_ALG_SR"),
    ("NET_CON_DomainName", "NET_ALG_DNS"),
    ("NET_CON_DomainName", "NET_CON_LocalDNSServer"),
    ("NET_CON_DomainName", "NET_CON_RootServer"),
    ("NET_CON_NAT", "NET_CON_NAPT"),
    ("NET_CON_NAT", "NET_CON_NATTable"),
    ("NET_CON_Confidentiality", "NET_ALG_SymmetricKey"),
    ("NET_CON_Confidentiality", "NET_ALG_PublicKey"),
    ("NET_CON_Confidentiality", "NET_ALG_AES"),
    ("NET_CON_Confidentiality", "NET_ALG_DES"),
    ("NET_CON_Integrity", "NET_ALG_MD5"),
    ("NET_CON_Integrity", "NET_ALG_SHA1"),
    ("NET_CON_Integrity", "NET_CON_MACDigest"),
    ("NET_CON_DigitalSignature", "NET_ALG_PublicKey"),
    ("NET_CON_Firewall", "NET_CON_PacketFilter"),
    ("NET_CON_Firewall", "NET_HW_IDS"),
)

# 20 Competency Questions (CQ-01 ~ CQ-20) from NET_ONTOLOGY_RAG_THESIS_PLAN.md §3.3
CQ_CHECKS: tuple[dict[str, Any], ...] = (
    {
        "id": "CQ-01",
        "title": "PrerequisiteOf 链条完整性",
        "concepts": (
            "NET_CON_CongestionControl",
            "NET_CON_SequenceNum",
            "NET_CON_Ack",
            "NET_CON_SlidingWindow",
            "NET_CON_RTT",
        ),
        "relations": (
            ({"NET_CON_SlidingWindow"}, {"NET_CON_CongestionControl"}, "PrerequisiteOf"),
        ),
    },
    {
        "id": "CQ-02",
        "title": "跨层次概念链路（HTTP封装全过程）",
        "concepts": (
            "NET_ALG_HTTP",
            "NET_ALG_TCP",
            "NET_CON_IP",
            "NET_CON_Ethernet",
        ),
        "relations": (
            ({"NET_CON_Ethernet", "NET_CON_DataLink"}, {"NET_CON_IP", "NET_CON_NetworkLayer"}, "PrerequisiteOf"),
            ({"NET_CON_IP", "NET_CON_NetworkLayer"}, {"NET_ALG_TCP", "NET_CON_Transport"}, "PrerequisiteOf"),
            ({"NET_ALG_TCP", "NET_CON_Transport"}, {"NET_ALG_HTTP", "NET_CON_ApplicationLayer"}, "PrerequisiteOf"),
        ),
    },
    {
        "id": "CQ-03",
        "title": "TCP 首部组成 PartOf 与状态关联",
        "concepts": (
            "NET_DS_TCPHeader",
            "NET_CON_SequenceNum",
            "NET_CON_Ack",
            "NET_DS_SYNFlag",
        ),
        "relations": (
            ({"NET_CON_SequenceNum"}, {"NET_DS_TCPHeader"}, "PartOf"),
            ({"NET_CON_Ack"}, {"NET_DS_TCPHeader"}, "PartOf"),
            ({"NET_DS_SYNFlag"}, {"NET_DS_TCPHeader"}, "PartOf"),
        ),
    },
    {
        "id": "CQ-04",
        "title": "IP 数据报 TTL 与路由器 ImplementedBy 协同",
        "concepts": (
            "NET_CON_TTL",
            "NET_CON_IPHeader",
            "NET_HW_Router",
            "NET_CON_Forwarding",
        ),
        "relations": (
            ({"NET_CON_TTL"}, {"NET_CON_IPHeader"}, "PartOf"),
            ({"NET_CON_Forwarding"}, {"NET_HW_Router"}, "ImplementedBy"),
        ),
    },
    {
        "id": "CQ-05",
        "title": "数据链路层与网络层寻址对比",
        "concepts": (
            "NET_CON_MACAddress",
            ("NET_CON_IP", "NET_CON_IPv4"),
            "NET_ALG_ARP",
        ),
        "relations": (
            ({"NET_CON_MACAddress"}, {"NET_CON_IP", "NET_CON_IPv4"}, "ContrastsWith"),
            ({"NET_CON_MACAddress"}, {"NET_ALG_ARP"}, "PrerequisiteOf"),
        ),
    },
    {
        "id": "CQ-06",
        "title": "SolvesProblem 拥塞控制缓解拥塞崩溃",
        "concepts": (
            "NET_STATE_CongestionCollapse",
            "NET_ALG_SlowStart",
            "NET_ALG_CongestionAvoid",
            "NET_ALG_FastRetransmit",
        ),
        "relations": (
            ({"NET_ALG_SlowStart"}, {"NET_STATE_CongestionCollapse"}, "SolvesProblem"),
            ({"NET_ALG_CongestionAvoid"}, {"NET_STATE_CongestionCollapse"}, "SolvesProblem"),
            ({"NET_ALG_FastRetransmit"}, {"NET_STATE_CongestionCollapse"}, "SolvesProblem"),
        ),
    },
    {
        "id": "CQ-07",
        "title": "STP 生成树协议解决广播风暴与二层环路",
        "concepts": (
            "NET_ALG_STP",
            "NET_STATE_BroadcastStorm",
            "NET_STATE_RoutingLoop",
        ),
        "relations": (
            ({"NET_ALG_STP"}, {"NET_STATE_BroadcastStorm"}, "SolvesProblem"),
            ({"NET_ALG_STP"}, {"NET_STATE_RoutingLoop"}, "SolvesProblem"),
        ),
    },
    {
        "id": "CQ-08",
        "title": "路由环路形成与缓解机制（TTL/RIP慢收敛）",
        "concepts": (
            "NET_STATE_RoutingLoop",
            "NET_CON_TTL",
            "NET_STATE_BadNewsSlow",
        ),
        "relations": (
            ({"NET_CON_TTL"}, {"NET_STATE_RoutingLoop"}, "SolvesProblem"),
            ({"NET_ALG_STP"}, {"NET_STATE_RoutingLoop"}, "SolvesProblem"),
        ),
    },
    {
        "id": "CQ-09",
        "title": "检错机制对比（CRC vs 校验和）",
        "concepts": (
            "NET_ALG_CRC",
            "NET_CON_Checksum",
            "NET_CON_BitError",
        ),
        "relations": (
            ({"NET_ALG_CRC"}, {"NET_CON_Checksum"}, "ContrastsWith"),
            ({"NET_ALG_CRC"}, {"NET_CON_BitError"}, "SolvesProblem"),
        ),
    },
    {
        "id": "CQ-10",
        "title": "介质争用机制对比（CSMA/CD vs CSMA/CA）",
        "concepts": (
            "NET_ALG_CSMACD",
            "NET_ALG_CSMACA",
            "NET_STATE_HiddenStation",
        ),
        "relations": (
            ({"NET_ALG_CSMACD"}, {"NET_ALG_CSMACA"}, "ContrastsWith"),
            ({"NET_ALG_CSMACA"}, {"NET_STATE_HiddenStation"}, "SolvesProblem"),
        ),
    },
    {
        "id": "CQ-11",
        "title": "局域网寻址与映射对比（MAC/ARP/转发表）",
        "concepts": (
            "NET_CON_MACAddress",
            "NET_ALG_ARP",
            "NET_DS_ForwardTable",
        ),
        "relations": (
            ({"NET_CON_MACAddress"}, {"NET_ALG_ARP"}, "PrerequisiteOf"),
            ({"NET_ALG_ARP"}, {"NET_DS_ForwardTable"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-12",
        "title": "传输层服务对比（TCP vs UDP）",
        "concepts": (
            "NET_ALG_TCP",
            "NET_ALG_UDP",
            "NET_CON_Transport",
        ),
        "relations": (
            ({"NET_ALG_TCP"}, {"NET_ALG_UDP"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-13",
        "title": "交换方式对比（电路交换 vs 分组交换）",
        "concepts": (
            "NET_CON_CircuitSwitch",
            "NET_CON_PacketSwitch",
        ),
        "relations": (
            ({"NET_CON_CircuitSwitch"}, {"NET_CON_PacketSwitch"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-14",
        "title": "控制机制辨析（流量控制 vs 拥塞控制）",
        "concepts": (
            "NET_CON_FlowControl",
            "NET_CON_CongestionControl",
        ),
        "relations": (
            ({"NET_CON_FlowControl"}, {"NET_CON_CongestionControl"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-15",
        "title": "路由选择算法对比（距离矢量 vs 链路状态）",
        "concepts": (
            "NET_ALG_DistanceVector",
            "NET_ALG_LinkState",
            "NET_ALG_RIP",
            "NET_ALG_OSPF",
        ),
        "relations": (
            ({"NET_ALG_DistanceVector"}, {"NET_ALG_LinkState"}, "ContrastsWith"),
            ({"NET_ALG_RIP"}, {"NET_ALG_OSPF"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-16",
        "title": "子网划分与 CIDR 聚合关系",
        "concepts": (
            "NET_CON_Subnet",
            "NET_CON_CIDR",
            "NET_CON_SubnetMask",
        ),
        "relations": (
            ({"NET_CON_Subnet"}, {"NET_CON_CIDR"}, "PrerequisiteOf"),
            ({"NET_CON_SubnetMask"}, {"NET_CON_CIDR"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-17",
        "title": "NAT 解决地址枯竭与破坏端到端加密",
        "concepts": (
            "NET_CON_NAT",
            "NET_STATE_IPv4Exhaust",
            "NET_CON_E2EEncryption",
        ),
        "relations": (
            ({"NET_CON_NAT"}, {"NET_STATE_IPv4Exhaust"}, "SolvesProblem"),
            ({"NET_CON_NAT"}, {"NET_CON_E2EEncryption"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-18",
        "title": "IPv4 与 IPv6 首部及演进对比",
        "concepts": (
            ("NET_CON_IP", "NET_CON_IPv4"),
            "NET_CON_IPv6",
        ),
        "relations": (
            ({"NET_CON_IP", "NET_CON_IPv4"}, {"NET_CON_IPv6"}, "ContrastsWith"),
        ),
    },
    {
        "id": "CQ-19",
        "title": "分层排障链路（Ping 与链路诊断）",
        "concepts": (
            "NET_ALG_PING",
            "NET_ALG_ICMP",
            "NET_ALG_ARP",
            "NET_ALG_DNS",
        ),
        "relations": (
            ({"NET_ALG_PING"}, {"NET_ALG_ICMP"}, "ImplementedBy"),
            ({"NET_CON_MACAddress"}, {"NET_ALG_ARP"}, "PrerequisiteOf"),
        ),
    },
    {
        "id": "CQ-20",
        "title": "网页访问全流程协同顺序",
        "concepts": (
            "NET_ALG_DNS",
            "NET_ALG_ARP",
            "NET_ALG_TCP",
            "NET_ALG_HTTP",
        ),
        "relations": (
            ({"NET_ALG_DNS"}, {"NET_ALG_HTTP"}, "PrerequisiteOf"),
            ({"NET_ALG_TCP", "NET_CON_Transport"}, {"NET_ALG_HTTP", "NET_CON_ApplicationLayer"}, "PrerequisiteOf"),
        ),
    },
)


@dataclass(frozen=True)
class Concept:
    id: str
    name: str
    type: str
    aliases: tuple[str, ...]


@dataclass
class ConceptIndex:
    """Alias -> concept id index with longest-match scanning."""

    concepts: dict[str, Concept] = field(default_factory=dict)
    alias_map: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    alias_lengths: list[str] = field(default_factory=list)

    @classmethod
    def from_concepts(cls, concepts: Iterable[Concept]) -> ConceptIndex:
        idx = cls()
        for c in concepts:
            idx.concepts[c.id] = c
            for alias in (c.name, *c.aliases):
                if c.id not in idx.alias_map[alias]:
                    idx.alias_map[alias].append(c.id)
        idx.alias_lengths = sorted(idx.alias_map, key=len, reverse=True)
        return idx

    def match(self, text: str) -> dict[str, int]:
        """Longest-match, non-overlapping concept counts for a text."""
        if not text:
            return {}
        taken: list[tuple[int, int]] = []
        counts: Counter[str] = Counter()
        for alias in self.alias_lengths:
            ids = self.alias_map[alias]
            if len(ids) != 1:
                continue
            cid = ids[0]
            start = 0
            while True:
                pos = text.find(alias, start)
                if pos < 0:
                    break
                start = pos + 1
                end = pos + len(alias)
                if any(pos < t_end and end > t_start for t_start, t_end in taken):
                    continue
                taken.append((pos, end))
                counts[cid] += 1
        return dict(counts)


def load_seed_concepts(path: Path | None = None) -> list[Concept]:
    raw = json.loads((path or SEED_PATH).read_text(encoding="utf-8"))
    return [
        Concept(
            id=item["id"],
            name=item["name"],
            type=item["type"],
            aliases=tuple(item.get("aliases") or ()),
        )
        for item in raw
    ]


def _chapter_index(section_path: str | None) -> int | None:
    if not section_path:
        return None
    m = CHAPTER_RE.search(section_path)
    if not m:
        return None
    val = m.group(1) or m.group(2)
    if val and val.isdigit():
        return int(val)
    # Map chinese numerals 一~九
    c_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
    for k, v in c_map.items():
        if k in section_path:
            return v
    return None


def _definition_sentences(text: str) -> list[str]:
    parts = re.split(r"[。；;\n]", text)
    return [p for p in parts if any(m in p for m in DEFINITION_MARKERS)]


def annotate_chunks(
    chunks: Iterable[dict[str, Any]],
    index: ConceptIndex,
    *,
    max_per_chunk: int = MAX_CONCEPTS_PER_CHUNK,
) -> list[dict[str, Any]]:
    """0-LLM chunk -> concept annotation with title/definition boosts."""
    annotations: list[dict[str, Any]] = []
    for chunk in chunks:
        content = chunk.get("content") or ""
        title = chunk.get("unit_title") or ""
        # Scan title and content together so concepts present in titles are detected
        combined_text = f"{title}\n{content}"
        counts = index.match(combined_text)
        if not counts:
            continue
        defs = " ".join(_definition_sentences(content))
        def_counts = index.match(defs)
        rows: list[dict[str, Any]] = []
        for cid, occ in counts.items():
            concept = index.concepts[cid]
            weight = float(occ)
            if concept.name in title or any(a in title for a in concept.aliases):
                weight += 2.0
            if def_counts.get(cid):
                weight += 1.0
            rows.append(
                {
                    "chunk_id": chunk["id"],
                    "concept_id": cid,
                    "occurrences": occ,
                    "weight": round(weight, 3),
                }
            )
        rows.sort(key=lambda r: (-r["weight"], r["concept_id"]))
        annotations.extend(rows[:max_per_chunk])
    return annotations


def build_contrast_candidates(
    questions: Iterable[dict[str, Any]],
    index: ConceptIndex,
) -> list[dict[str, Any]]:
    """Contrast pairs confirmed by exam questions (408 考点对齐) and slide chunks."""
    pair_hits: dict[tuple[str, str], list[str]] = defaultdict(list)
    for q in questions:
        counts = index.match(q.get("content") or "")
        for a, b in CONTRAST_PAIRS:
            if counts.get(a) and counts.get(b):
                pair_hits[(a, b)].append(q["id"])
    relations: list[dict[str, Any]] = []
    for a, b in CONTRAST_PAIRS:
        qids = pair_hits.get((a, b), [])
        relations.append(
            {
                "source_id": a,
                "target_id": b,
                "relation_type": "ContrastsWith",
                "strength": "weak",
                "signal": "exam_contrast" if qids else "curated_pair",
                "confidence": (
                    round(min(0.9, 0.6 + 0.1 * (len(qids) - 1)), 3)
                    if qids
                    else 0.55
                ),
                "evidence_question_ids": qids,
                "evidence_chunk_ids": [],
            }
        )
    relations.sort(key=lambda r: -r["confidence"])
    return relations


def build_curated_prerequisite_candidates() -> list[dict[str, Any]]:
    """Expert-calibrated prerequisite pairs."""
    return [
        {
            "source_id": base,
            "target_id": dependent,
            "relation_type": "PrerequisiteOf",
            "strength": "strong",
            "signal": "curated_prerequisite",
            "confidence": 0.8,
            "evidence_chunk_ids": [],
            "evidence_question_ids": [],
        }
        for base, dependent in CURATED_PREREQUISITE_PAIRS
    ]


def build_problem_solution_candidates() -> list[dict[str, Any]]:
    """Algorithm / Mechanism -> Mitigated Network Problem / State."""
    return [
        {
            "source_id": solution,
            "target_id": problem,
            "relation_type": "SolvesProblem",
            "strength": "strong",
            "signal": "curated_mapping",
            "confidence": 0.85,
            "evidence_question_ids": [],
            "evidence_chunk_ids": [],
        }
        for solution, problem in PROBLEM_SOLUTION_PAIRS
    ]


def build_part_of_candidates() -> list[dict[str, Any]]:
    """DataStructure / Field -> Protocol / Segment / Datagram / Frame."""
    return [
        {
            "source_id": part,
            "target_id": whole,
            "relation_type": "PartOf",
            "strength": "strong",
            "signal": "part_of",
            "confidence": 0.85,
            "evidence_chunk_ids": [],
            "evidence_question_ids": [],
        }
        for part, whole in PART_OF_PAIRS
    ]


def build_implemented_by_candidates() -> list[dict[str, Any]]:
    """Abstract Mechanism -> Concrete Algorithm / Hardware / DataStructure."""
    return [
        {
            "source_id": mechanism,
            "target_id": implementer,
            "relation_type": "ImplementedBy",
            "strength": "strong",
            "signal": "implemented_by",
            "confidence": 0.85,
            "evidence_chunk_ids": [],
            "evidence_question_ids": [],
        }
        for mechanism, implementer in IMPLEMENTED_BY_PAIRS
    ]


def build_prerequisite_candidates(
    chunks: Iterable[dict[str, Any]],
    index: ConceptIndex,
    *,
    min_cooccurrence: int = 2,
    max_weak: int = 400,
) -> list[dict[str, Any]]:
    """Definition-sentence (strong), layer stack (strong) and Jaccard co-occurrence (weak)."""
    strong: list[dict[str, Any]] = []
    chunk_list = list(chunks)
    concept_chunks: dict[str, set[str]] = defaultdict(set)
    concept_chapters: dict[str, list[int]] = defaultdict(list)
    concept_ordinals: dict[str, list[int]] = defaultdict(list)

    for chunk in chunk_list:
        content = chunk.get("content") or ""
        title = chunk.get("unit_title") or ""
        combined = f"{title}\n{content}"
        counts = index.match(combined)
        cid_set = set(counts.keys())
        ch = _chapter_index(chunk.get("section_path"))
        ordinal = chunk.get("unit_ordinal", 0)

        for cid in cid_set:
            concept_chunks[cid].add(chunk["id"])
            if ch is not None:
                concept_chapters[cid].append(ch)
            concept_ordinals[cid].append(int(ordinal))

        # strong A: explicit definition/dependency phrases
        for sentence in re.split(r"[。；;\n]", content):
            for pattern, base_key, dep_key in DEFINITION_PHRASES:
                for m in pattern.finditer(sentence):
                    groups = list(m.groups())
                    if len(groups) < 2 or not groups[0] or not groups[1]:
                        continue
                    base_text = groups[0] if base_key == "g1" else groups[1]
                    dep_text = groups[1] if dep_key == "g2" else groups[0]
                    base_ids = index.match(base_text)
                    dep_ids = index.match(dep_text)
                    for b, _ in base_ids.items():
                        for d, _ in dep_ids.items():
                            if b == d:
                                continue
                            strong.append(
                                {
                                    "source_id": b,
                                    "target_id": d,
                                    "relation_type": "PrerequisiteOf",
                                    "strength": "strong",
                                    "signal": "definition_phrase",
                                    "confidence": 0.75,
                                    "evidence_chunk_ids": [chunk["id"]],
                                    "evidence_question_ids": [],
                                }
                            )

        # strong B: protocol layer stack slides (Ethernet -> IP -> TCP -> HTTP)
        present_layers = [
            [cid for cid in layer if cid in cid_set] for layer in STACK_LAYERS
        ]
        filled = [layer for layer in present_layers if layer]
        if len(filled) >= MIN_STACK_LAYERS:
            for lower, higher in zip(filled, filled[1:]):
                for b in lower:
                    for d in higher:
                        if b == d:
                            continue
                        strong.append(
                            {
                                "source_id": b,
                                "target_id": d,
                                "relation_type": "PrerequisiteOf",
                                "strength": "strong",
                                "signal": "layer_stack",
                                "confidence": 0.8,
                                "evidence_chunk_ids": [chunk["id"]],
                                "evidence_question_ids": [],
                            }
                        )

    # weak: cross-chunk Jaccard similarity & chapter/ordinal precedence
    all_concepts = list(concept_chunks.keys())
    candidate_pairs: list[tuple[float, str, str, list[str]]] = []

    def median(lst: list[int], default: float = 99.0) -> float:
        if not lst:
            return default
        s = sorted(lst)
        n = len(s)
        return float(s[n // 2]) if n % 2 == 1 else (s[n // 2 - 1] + s[n // 2]) / 2.0

    strong_pairs = {(r["source_id"], r["target_id"]) for r in strong}

    for i, a in enumerate(all_concepts):
        chunks_a = concept_chunks[a]
        if len(chunks_a) < min_cooccurrence:
            continue
        ch_a = median(concept_chapters[a])
        ord_a = median(concept_ordinals[a])
        for b in all_concepts[i + 1:]:
            chunks_b = concept_chunks[b]
            if len(chunks_b) < min_cooccurrence:
                continue
            common = chunks_a & chunks_b
            if len(common) < min_cooccurrence:
                continue
            jaccard = len(common) / len(chunks_a | chunks_b)
            if jaccard < 0.05:
                continue

            ch_b = median(concept_chapters[b])
            ord_b = median(concept_ordinals[b])

            # Determine temporal order: Chapter A < Chapter B, or same chapter with earlier ordinal
            if ch_a < ch_b or (ch_a == ch_b and ord_a < ord_b):
                src, tgt = a, b
            elif ch_b < ch_a or (ch_b == ch_a and ord_b < ord_a):
                src, tgt = b, a
            else:
                continue

            if (src, tgt) in strong_pairs:
                continue

            candidate_pairs.append((jaccard, src, tgt, list(common)[:8]))

    candidate_pairs.sort(key=lambda x: -x[0])
    weak: list[dict[str, Any]] = []
    for jaccard, src, tgt, ev in candidate_pairs[:max_weak]:
        conf = round(min(0.65, 0.3 + jaccard * 0.8), 3)
        weak.append(
            {
                "source_id": src,
                "target_id": tgt,
                "relation_type": "PrerequisiteOf",
                "strength": "weak",
                "signal": "chapter_order_jaccard",
                "confidence": conf,
                "evidence_chunk_ids": ev,
                "evidence_question_ids": [],
            }
        )

    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for rel in strong + weak:
        key = (rel["source_id"], rel["target_id"], rel["relation_type"])
        cur = merged.get(key)
        if cur is None:
            merged[key] = rel
            continue
        cur["evidence_chunk_ids"] = list(
            dict.fromkeys(cur["evidence_chunk_ids"] + rel["evidence_chunk_ids"])
        )[:8]
        cur["confidence"] = round(min(0.95, max(cur["confidence"], rel["confidence"])), 3)
        if rel["strength"] == "strong":
            cur["strength"] = "strong"
    return sorted(
        merged.values(),
        key=lambda r: (r["relation_type"], -r["confidence"], r["source_id"]),
    )


def merge_relations(relations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge relations sharing (source, target, type) from different signals."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for rel in relations:
        key = (rel["source_id"], rel["target_id"], rel["relation_type"])
        cur = merged.get(key)
        if cur is None:
            merged[key] = {
                **rel,
                "evidence_chunk_ids": list(rel.get("evidence_chunk_ids") or []),
                "evidence_question_ids": list(rel.get("evidence_question_ids") or []),
            }
            continue
        cur["evidence_chunk_ids"] = list(
            dict.fromkeys(cur["evidence_chunk_ids"] + (rel.get("evidence_chunk_ids") or []))
        )[:8]
        cur["evidence_question_ids"] = list(
            dict.fromkeys(
                cur["evidence_question_ids"] + (rel.get("evidence_question_ids") or [])
            )
        )[:8]
        cur["confidence"] = round(
            min(0.98, max(cur["confidence"], rel.get("confidence", 0.0)) + 0.05), 3
        )
        if rel.get("strength") == "strong":
            cur["strength"] = "strong"
        signals = set(str(cur.get("signal", "")).split("|")) | {
            str(rel.get("signal", ""))
        }
        cur["signal"] = "|".join(sorted(x for x in signals if x))
    return list(merged.values())


def find_cycles(relations: Iterable[dict[str, Any]]) -> list[list[str]]:
    """Kahn-style DFS cycle detection for strong prerequisite edges."""
    graph: dict[str, list[str]] = defaultdict(list)
    for rel in relations:
        if rel.get("strength") != "strong" or rel.get("relation_type") != "PrerequisiteOf":
            continue
        graph[rel["source_id"]].append(rel["target_id"])
    state: dict[str, int] = {}
    cycles: list[list[str]] = []

    def visit(node: str, stack: list[str]) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt, 0) == 0:
                visit(nxt, stack)
            elif state.get(nxt) == 1 and nxt in stack:
                cycles.append(stack[stack.index(nxt):] + [nxt])
        stack.pop()
        state[node] = 2

    for node in list(graph):
        if state.get(node, 0) == 0:
            visit(node, [])
    return cycles


def break_cycles(relations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Break any detected cycles in strong PrerequisiteOf relations by removing the lowest confidence edge."""
    cleaned = list(relations)
    while True:
        cycles = find_cycles(cleaned)
        if not cycles:
            break
        cycle = cycles[0]
        edges_in_cycle = list(zip(cycle[:-1], cycle[1:]))
        # Find edge with lowest confidence in the cycle
        lowest_edge = None
        min_conf = 999.0
        for u, v in edges_in_cycle:
            for r in cleaned:
                if (
                    r.get("source_id") == u
                    and r.get("target_id") == v
                    and r.get("relation_type") == "PrerequisiteOf"
                    and r.get("strength") == "strong"
                ):
                    if r.get("confidence", 0.0) < min_conf:
                        min_conf = r.get("confidence", 0.0)
                        lowest_edge = (u, v)
        if lowest_edge:
            cleaned = [
                r for r in cleaned
                if not (
                    r.get("source_id") == lowest_edge[0]
                    and r.get("target_id") == lowest_edge[1]
                    and r.get("relation_type") == "PrerequisiteOf"
                    and r.get("strength") == "strong"
                )
            ]
        else:
            break
    return cleaned


def transitive_reduce(relations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop edges implied by a longer path (strong PrerequisiteOf edges only)."""
    rels = list(relations)
    strong = [
        r for r in rels
        if r.get("strength") == "strong" and r.get("relation_type") == "PrerequisiteOf"
    ]
    other = [
        r for r in rels
        if not (r.get("strength") == "strong" and r.get("relation_type") == "PrerequisiteOf")
    ]
    graph: dict[str, set[str]] = defaultdict(set)
    for r in strong:
        graph[r["source_id"]].add(r["target_id"])

    def reaches(start: str, goal: str, skip: tuple[str, str]) -> bool:
        stack = [start]
        seen = {start}
        while stack:
            node = stack.pop()
            for nxt in graph.get(node) or set():
                if (node, nxt) == skip:
                    continue
                if nxt == goal:
                    return True
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        return False

    keep_strong: list[dict[str, Any]] = []
    for rel in strong:
        key = (rel["source_id"], rel["target_id"])
        if reaches(key[0], key[1], key):
            continue
        keep_strong.append(rel)
    return keep_strong + other


def adjudicate_relations(
    relations: Iterable[dict[str, Any]],
    *,
    min_confidence_for_active: float = 0.6,
) -> list[dict[str, Any]]:
    """Adjudicate relations: promote verified and high-confidence relations to 'active'."""
    adjudicated: list[dict[str, Any]] = []
    for r in relations:
        rel = dict(r)
        sig = str(rel.get("signal", ""))
        conf = float(rel.get("confidence", 0.0))
        # High confidence / authoritative signals become active
        is_curated_or_grounded = any(
            k in sig
            for k in (
                "layer_stack",
                "curated_prerequisite",
                "definition_phrase",
                "exam_contrast",
                "curated_mapping",
                "part_of",
                "implemented_by",
            )
        )
        if is_curated_or_grounded or conf >= min_confidence_for_active:
            rel["status"] = "active"
        else:
            rel["status"] = "pending"
        adjudicated.append(rel)
    return adjudicated


def evaluate_cqs(
    concepts: Iterable[str],
    relations: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Check all 20 CQs against the candidate/active relation graph."""
    known = set(concepts)
    rel_keys = {
        (r["source_id"], r["target_id"], r["relation_type"]) for r in relations
    }

    def has_relation(sources: set[str], targets: set[str], rtype: str) -> bool:
        for src, tgt, kind in rel_keys:
            if kind != rtype:
                continue
            if src in sources and tgt in targets:
                return True
            # ContrastsWith 在 OWL 2 DL 中是对称关系，双向等价
            if rtype == "ContrastsWith" and tgt in sources and src in targets:
                return True
        return False

    def has_concept(spec: str | tuple[str, ...] | set[str]) -> bool:
        if isinstance(spec, str):
            return spec in known
        return any(cid in known for cid in spec)

    report: list[dict[str, Any]] = []
    for check in CQ_CHECKS:
        missing_concepts = [
            c if isinstance(c, str) else c[0]
            for c in check["concepts"]
            if not has_concept(c)
        ]
        found = [
            [sorted(sources), sorted(targets), rtype]
            for sources, targets, rtype in check["relations"]
            if has_relation(sources, targets, rtype)
        ]
        missing_relations = [
            [sorted(sources), sorted(targets), rtype]
            for sources, targets, rtype in check["relations"]
            if not has_relation(sources, targets, rtype)
        ]
        report.append(
            {
                "cq": check["id"],
                "title": check["title"],
                "concepts_required": len(check["concepts"]),
                "concepts_missing": missing_concepts,
                "relations_required": len(check["relations"]),
                "relations_found": len(found),
                "relations_missing": missing_relations,
                "status": (
                    "pass"
                    if not missing_concepts and not missing_relations
                    else "partial"
                    if not missing_concepts
                    else "fail"
                ),
            }
        )
    return report
