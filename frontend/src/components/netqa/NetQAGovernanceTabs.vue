<template>
  <div class="space-y-6">
    <!-- 顶部指标概览 -->
    <div class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-6 shadow-sm">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div class="flex items-center gap-2">
            <router-link
              :to="'/courses/' + courseId"
              class="inline-flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            >
              <el-icon><ArrowLeft /></el-icon> 返回课程
            </router-link>
            <span
              class="text-[11px] px-2 py-0.5 rounded-full border border-[var(--border-default)]"
              :class="isTeacher
                ? 'bg-[var(--color-primary-light)] text-[var(--color-primary)]'
                : 'bg-[var(--bg-primary)] text-[var(--text-secondary)]'"
            >
              {{ isTeacher ? '教师 4-Tab 本体治理台 · 第8版引擎' : '学生只读课程知识地图' }}
            </span>
          </div>
          <h1 class="text-2xl font-bold text-[var(--text-primary)] tracking-tight mt-2">
            {{ courseName }} · {{ isTeacher ? '动态本体治理与存储' : '知识地图' }}
          </h1>
          <p class="text-sm text-[var(--text-secondary)] mt-1">
            {{ isTeacher
              ? 'A-Box 增量审核 · T-Box 受控扩展 (Palantir Action Type) · OWL 2 DL / Neo4j 双轨发布'
              : '浏览《计算机网络（第8版）》概念先修拓扑与易混对比关系，点击概念即可发起本体引导问答' }}
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <el-button
            size="small"
            plain
            @click="router.push({ path: '/chat', query: { mode: 'ontology', course_id: courseId } })"
          >
            前往本体问答
          </el-button>
          <el-button
            v-if="isTeacher"
            size="small"
            plain
            @click="openAblationModal"
          >
            消融评测报告
          </el-button>
          <el-button
            v-if="isTeacher"
            size="small"
            type="primary"
            :loading="publishing"
            @click="handlePublishOntology"
          >
            一键发布本体
          </el-button>
        </div>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-5 pt-5 border-t border-[var(--border-default)]">
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">课程概念</div>
          <div class="text-lg font-bold tabular-nums text-[var(--text-primary)] mt-0.5">
            {{ statusSummary.concepts }} 个
          </div>
          <div class="text-[11px] text-[var(--text-secondary)]">
            语料切片 {{ statusSummary.chunks }} 块
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">关系拓扑</div>
          <div class="text-lg font-bold tabular-nums text-[var(--text-primary)] mt-0.5">
            {{ statusSummary.relationsTotal }} 条
          </div>
          <div class="text-[11px]" style="color: var(--color-success)">
            {{ statusSummary.relationsActive }} active / {{ statusSummary.relationsPending }} pending
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]" data-test="kpi-cq-guard">
          <div class="text-xs text-[var(--text-muted)]">CQ 与 C1–C3 护栏</div>
          <div class="text-lg font-bold tabular-nums mt-0.5 flex items-baseline gap-1.5" style="color: var(--color-success)">
            <span>{{ reportSummary.cqPassed }} / {{ reportSummary.cqTotal }} PASS</span>
            <span
              v-if="reportSummary.cqFail > 0"
              class="text-xs font-medium"
              style="color: var(--color-warning)"
            >
              · {{ reportSummary.cqFail }} FAIL
            </span>
          </div>
          <div class="text-[11px] text-[var(--text-muted)]">
            约束违例 {{ reportSummary.violations }} · 推理边 {{ reportSummary.inferred }}
          </div>
        </div>
        <div class="bg-[var(--bg-primary)] p-3 rounded-lg border border-[var(--border-default)]">
          <div class="text-xs text-[var(--text-muted)]">Neo4j 图数据库</div>
          <div class="text-lg font-bold tabular-nums text-[var(--text-primary)] mt-0.5">
            {{ neo4jStats.connected ? `${neo4jStats.nodes} 节点` : '降级模式' }}
          </div>
          <div class="text-[11px] text-[var(--text-muted)]">
            {{ neo4jStats.connected ? `${neo4jStats.relations} 关系已同步` : '当前走 PG 内存拓扑' }}
          </div>
        </div>
      </div>
    </div>

    <!-- 主工作区 Tabs（教师 4-Tab / 学生只读 1-Tab） -->
    <div class="bg-[var(--bg-secondary)] border border-[var(--border-default)] rounded-xl p-5 shadow-sm">
      <el-tabs v-model="activeTab">
        <!-- Tab 1: 图谱总览与概念治理 -->
        <el-tab-pane label="1. 图谱总览与概念治理" name="overview">
          <div class="space-y-5">
            <div class="flex flex-wrap items-center gap-3">
              <el-input
                v-model="subgraphQuery"
                size="small"
                placeholder="输入概念或问题查看先修/对比子图（如 TCP 拥塞控制）"
                class="w-72"
                clearable
                @keyup.enter="triggerSubgraphSearch"
              />
              <el-radio-group v-model="subgraphHops" size="small">
                <el-radio-button :value="1">1 跳</el-radio-button>
                <el-radio-button :value="2">2 跳</el-radio-button>
                <el-radio-button :value="3">3 跳</el-radio-button>
              </el-radio-group>
              <el-button size="small" type="primary" @click="triggerSubgraphSearch">
                探查子图
              </el-button>
              <el-button
                v-if="activeSubgraphQuery"
                size="small"
                plain
                @click="askWithSubgraphQuery"
              >
                用该概念发起问答
              </el-button>
            </div>

            <OntologySubgraphCard
              :query="activeSubgraphQuery"
              :hops="subgraphHops"
              mode="full"
              endpoint="/experimental/netqa/ontology/subgraph"
              heading="【第8版教学本体 · 局部认知子图】"
              empty-text="输入课程概念（如 拥塞控制 / ARP / TCP）查看先修与易混拓扑。"
            />

            <!-- 教师专属：快速概念治理 (CurateConceptAction) -->
            <div
              v-if="isTeacher"
              class="p-4 rounded-xl bg-[var(--bg-primary)] border border-[var(--border-default)] space-y-3"
              data-test="concept-curate-panel"
            >
              <div class="flex items-center justify-between">
                <h3 class="text-sm font-semibold text-[var(--text-primary)]">
                  概念治理（CurateConceptAction · 自动复检 C1 值域约束）
                </h3>
                <span class="text-xs text-[var(--text-muted)]">PATCH /api/teacher/concepts/{id}</span>
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">概念 ID</label>
                  <el-input v-model="curateForm.concept_id" size="small" placeholder="如 NET_CON_BitError" />
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">实体类型</label>
                  <el-select v-model="curateForm.concept_type" size="small" clearable placeholder="保持不变" class="w-full">
                    <el-option v-for="t in CONCEPT_TYPES" :key="t" :label="t" :value="t" />
                  </el-select>
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">状态</label>
                  <el-select v-model="curateForm.status" size="small" clearable placeholder="保持不变" class="w-full">
                    <el-option label="active (生效)" value="active" />
                    <el-option label="pending (待审)" value="pending" />
                    <el-option label="rejected (驳回)" value="rejected" />
                  </el-select>
                </div>
                <el-button
                  size="small"
                  type="primary"
                  :loading="curating"
                  :disabled="!curateForm.concept_id.trim()"
                  @click="submitCurateConcept"
                >
                  提交概念修改
                </el-button>
              </div>
              <div>
                <label class="block text-xs text-[var(--text-muted)] mb-1">别名列表（可选，逗号分隔）</label>
                <el-input
                  v-model="curateForm.aliasesRaw"
                  size="small"
                  placeholder="留空不改；如：三次握手, Three-way Handshake"
                />
              </div>
            </div>
          </div>
        </el-tab-pane>

        <!-- Tab 2: 候选关系终审队列（仅教师） -->
        <el-tab-pane v-if="isTeacher" :label="`2. 候选关系审核 (${pendingRelations.length})`" name="review">
          <div class="space-y-4">
            <div class="flex flex-wrap items-center gap-3">
              <el-select
                v-model="pendingRelType"
                size="small"
                clearable
                placeholder="筛选关系类型"
                class="w-44"
                @change="loadPendingRelations"
              >
                <el-option v-for="t in RELATION_TYPES" :key="t" :label="t" :value="t" />
              </el-select>
              <el-button size="small" :loading="pendingLoading" @click="loadPendingRelations">
                刷新队列
              </el-button>
              <span class="text-xs text-[var(--text-muted)]">
                每条终审动作均走 ReviewRelationAction 并自动失效概念缓存
              </span>
            </div>

            <div v-if="pendingLoading && pendingRelations.length === 0" class="py-8 text-center text-xs text-[var(--text-muted)]">
              加载待审候选边中...
            </div>
            <div v-else-if="pendingRelations.length === 0" class="py-10 text-center text-sm text-[var(--text-muted)]">
              当前没有待审核的候选关系边
            </div>
            <div v-else class="space-y-3" data-test="pending-relations-list">
              <div
                v-for="rel in pendingRelations"
                :key="rel.id"
                class="p-4 rounded-xl bg-[var(--bg-primary)] border border-[var(--border-default)] space-y-2.5"
              >
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="flex flex-wrap items-center gap-2 text-sm">
                    <span class="font-semibold text-[var(--text-primary)]">{{ rel.source_name || rel.source_id }}</span>
                    <span class="text-xs px-2 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--color-primary)] font-mono">
                      {{ rel.relation_type }} ({{ rel.strength }})
                    </span>
                    <span class="font-semibold text-[var(--text-primary)]">{{ rel.target_name || rel.target_id }}</span>
                  </div>
                  <div class="flex items-center gap-1.5">
                    <span class="text-xs tabular-nums text-[var(--text-muted)] mr-2">
                      置信度 {{ Number(rel.confidence || 0).toFixed(2) }} · {{ rel.signal }}
                    </span>
                    <el-button
                      size="small"
                      type="success"
                      plain
                      :loading="reviewingId === rel.id"
                      @click="handleReviewRelation(rel.id, 'approve')"
                    >
                      通过
                    </el-button>
                    <el-button
                      size="small"
                      type="danger"
                      plain
                      :loading="reviewingId === rel.id"
                      @click="handleReviewRelation(rel.id, 'reject')"
                    >
                      驳回
                    </el-button>
                    <el-button
                      size="small"
                      plain
                      :loading="reviewingId === rel.id"
                      @click="handleReviewRelation(rel.id, 'defer')"
                    >
                      暂缓
                    </el-button>
                  </div>
                </div>

                <div
                  v-if="rel.llm_verdict || rel.llm_reason"
                  class="text-xs p-2.5 rounded-lg bg-[var(--bg-secondary)] text-[var(--text-secondary)]"
                >
                  <span class="font-medium text-[var(--text-primary)]">LLM 复判：</span>
                  <span v-if="rel.llm_verdict" class="font-mono mr-2">[{{ rel.llm_verdict }}]</span>
                  <span>{{ rel.llm_reason || '无说明' }}</span>
                </div>

                <div
                  v-if="rel.evidence_quote"
                  class="text-xs p-2.5 rounded-lg border-l-2 border-[var(--color-primary)] bg-[var(--bg-secondary)] text-[var(--text-secondary)]"
                >
                  原文锚定证据：“{{ rel.evidence_quote }}”
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <!-- Tab 3: T-Box 受控扩展与存储发布（仅教师） -->
        <el-tab-pane v-if="isTeacher" :label="`3. T-Box 受控扩展与存储 (${tboxItems.length})`" name="tbox">
          <div class="space-y-6">
            <!-- 核心只读保护区 -->
            <div class="p-4 rounded-xl bg-[var(--bg-primary)] border border-[var(--border-default)] space-y-2">
              <div class="text-xs font-semibold text-[var(--text-primary)]">核心受保护 T-Box（只读，不可删改）</div>
              <div class="flex flex-wrap gap-1.5 text-xs">
                <span class="text-[var(--text-muted)] mr-1">核心类 ({{ tboxCoreClasses.length }})：</span>
                <span
                  v-for="c in tboxCoreClasses"
                  :key="c"
                  class="px-2 py-0.5 rounded bg-[var(--bg-secondary)] border border-[var(--border-default)] font-mono text-[var(--text-primary)]"
                >{{ c }}</span>
              </div>
              <div class="flex flex-wrap gap-1.5 text-xs">
                <span class="text-[var(--text-muted)] mr-1">核心关系 ({{ tboxCoreRelations.length }})：</span>
                <span
                  v-for="r in tboxCoreRelations"
                  :key="r"
                  class="px-2 py-0.5 rounded bg-[var(--bg-secondary)] border border-[var(--border-default)] font-mono text-[var(--text-primary)]"
                >{{ r }}</span>
              </div>
            </div>

            <!-- 提议新 T-Box 扩展 -->
            <div class="p-4 rounded-xl bg-[var(--bg-primary)] border border-[var(--border-default)] space-y-3">
              <div class="text-sm font-semibold text-[var(--text-primary)]">
                提议 T-Box 受控扩展（ProposeAndApproveTBoxAction）
              </div>
              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">扩展类别</label>
                  <el-radio-group v-model="tboxForm.kind" size="small">
                    <el-radio-button value="class">新概念类 (Class)</el-radio-button>
                    <el-radio-button value="relation">新关系类型 (Relation)</el-radio-button>
                  </el-radio-group>
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">OWL 标识符 (NCName)</label>
                  <el-input v-model="tboxForm.code_name" size="small" placeholder="如 ProtocolLayer / Encapsulates" />
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">中文名称</label>
                  <el-input v-model="tboxForm.display_name" size="small" placeholder="如 协议层次 / 封装关系" />
                </div>
              </div>

              <div v-if="tboxForm.kind === 'class'" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">父类 (默认 TeachingEntity)</label>
                  <el-select v-model="tboxForm.parent_class" size="small" class="w-full">
                    <el-option :label="tboxTopClass" :value="tboxTopClass" />
                    <el-option v-for="c in tboxCoreClasses" :key="c" :label="c" :value="c" />
                  </el-select>
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">教学理由</label>
                  <el-input v-model="tboxForm.reason" size="small" placeholder="说明为何需扩展该概念类别" />
                </div>
              </div>

              <div v-else class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">定义域 (Domain，可选)</label>
                  <el-select v-model="tboxForm.domain_class" size="small" clearable class="w-full">
                    <el-option v-for="c in tboxCoreClasses" :key="c" :label="c" :value="c" />
                  </el-select>
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">值域 (Range，可选)</label>
                  <el-select v-model="tboxForm.range_class" size="small" clearable class="w-full">
                    <el-option v-for="c in tboxCoreClasses" :key="c" :label="c" :value="c" />
                  </el-select>
                </div>
                <div>
                  <label class="block text-xs text-[var(--text-muted)] mb-1">OWL 公理特性（互斥自动校验）</label>
                  <el-select v-model="tboxForm.axioms" size="small" multiple collapse-tags class="w-full">
                    <el-option v-for="ax in AXIOM_WHITELIST" :key="ax" :label="ax" :value="ax" />
                  </el-select>
                </div>
              </div>

              <div class="flex items-center justify-between pt-1">
                <el-checkbox v-model="tboxForm.auto_approve">校验通过后立即生效</el-checkbox>
                <el-button
                  size="small"
                  type="primary"
                  :loading="tboxSubmitting"
                  :disabled="!tboxForm.code_name.trim() || !tboxForm.display_name.trim()"
                  @click="submitTboxProposal"
                >
                  提交扩展提议
                </el-button>
              </div>
            </div>

            <!-- 扩展列表 -->
            <div class="space-y-2">
              <div class="text-xs font-semibold text-[var(--text-secondary)]">已登记 T-Box 扩展</div>
              <div v-if="tboxItems.length === 0" class="text-xs text-[var(--text-muted)] py-4">
                暂无自定义扩展，当前运行在核心 5+5 T-Box 模式。
              </div>
              <div
                v-for="ext in tboxItems"
                :key="ext.id"
                class="p-3 rounded-lg bg-[var(--bg-primary)] border border-[var(--border-default)] flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div class="space-y-0.5">
                  <div class="flex items-center gap-2">
                    <span class="px-1.5 py-0.5 rounded bg-[var(--bg-tertiary)] font-mono">{{ ext.kind }}</span>
                    <strong class="text-[var(--text-primary)]">{{ ext.display_name }}</strong>
                    <span class="font-mono text-[var(--text-muted)]">({{ ext.code_name }})</span>
                    <span
                      class="px-1.5 py-0.5 rounded-full"
                      :class="ext.status === 'approved'
                        ? 'bg-[var(--color-success-light)] text-[var(--color-success)]'
                        : ext.status === 'rejected'
                          ? 'bg-[var(--color-error-light)] text-[var(--color-error)]'
                          : 'bg-[var(--bg-secondary)] text-[var(--text-muted)]'"
                    >
                      {{ ext.status }}
                    </span>
                  </div>
                  <div class="text-[var(--text-muted)]">
                    {{ ext.reason || '无备注' }}
                    <span v-if="ext.axioms?.axioms?.length"> · 公理：{{ ext.axioms.axioms.join(', ') }}</span>
                  </div>
                </div>
                <div v-if="ext.status === 'pending'" class="flex items-center gap-1.5">
                  <el-button size="small" type="success" plain @click="handleReviewTbox(ext.id, 'approve')">批准</el-button>
                  <el-button size="small" type="danger" plain @click="handleReviewTbox(ext.id, 'reject')">拒绝</el-button>
                </div>
              </div>
            </div>

            <!-- OWL 导出与 Neo4j 双轨存储操作 -->
            <div class="p-4 rounded-xl bg-[var(--bg-primary)] border border-[var(--border-default)] flex flex-wrap items-center justify-between gap-3">
              <div>
                <div class="text-sm font-semibold text-[var(--text-primary)]">OWL 2 DL 文件导出与 Neo4j 图库同步</div>
                <div class="text-xs text-[var(--text-muted)] mt-0.5">
                  支持下载标准 RDF/XML (.owl) 与 Turtle (.ttl) 文件，或将当前已认证本体幂等 MERGE 同步至 Neo4j
                </div>
              </div>
              <div class="flex flex-wrap items-center gap-2">
                <el-button size="small" plain :loading="exportingFmt === 'owl'" @click="downloadOwl('owl')">
                  下载 .owl
                </el-button>
                <el-button size="small" plain :loading="exportingFmt === 'ttl'" @click="downloadOwl('ttl')">
                  下载 .ttl
                </el-button>
                <el-button size="small" type="primary" plain :loading="syncingNeo4j" @click="handleSyncNeo4j">
                  同步 Neo4j
                </el-button>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <!-- Tab 4: Action Type 操作审计时间线（仅教师） -->
        <el-tab-pane v-if="isTeacher" :label="`4. 受控动作审计 (${actionLogs.length})`" name="actions">
          <div class="space-y-4">
            <div class="flex flex-wrap items-center gap-3">
              <el-select
                v-model="actionFilter"
                size="small"
                clearable
                placeholder="筛选 Action Type"
                class="w-60"
                @change="loadActions"
              >
                <el-option v-for="at in ACTION_TYPES" :key="at" :label="at" :value="at" />
              </el-select>
              <el-button size="small" :loading="actionsLoading" @click="loadActions">刷新审计</el-button>
            </div>

            <div v-if="actionLogs.length === 0" class="py-8 text-center text-xs text-[var(--text-muted)]">
              暂无受控动作审计记录
            </div>
            <div v-else class="divide-y divide-[var(--border-default)] rounded-xl border border-[var(--border-default)] bg-[var(--bg-primary)] overflow-hidden">
              <div
                v-for="a in actionLogs"
                :key="a.id"
                class="p-3.5 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2"
              >
                <div class="space-y-1 min-w-0">
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="font-mono font-semibold text-[var(--text-primary)]">{{ a.action_type }}</span>
                    <span
                      class="px-1.5 py-0.5 rounded-full"
                      :class="a.validation_passed
                        ? 'bg-[var(--color-success-light)] text-[var(--color-success)]'
                        : 'bg-[var(--color-error-light)] text-[var(--color-error)]'"
                    >
                      {{ a.validation_passed ? '校验通过' : '护栏拦截' }}
                    </span>
                    <span v-if="a.actor_role" class="text-[var(--text-muted)]">角色：{{ a.actor_role }}</span>
                    <span v-if="a.target_id" class="font-mono text-[var(--text-muted)]">目标：{{ a.target_id }}</span>
                  </div>
                  <div v-if="a.error_msg" class="text-[var(--color-error)]">{{ a.error_msg }}</div>
                </div>
                <div class="text-[var(--text-muted)] shrink-0 tabular-nums">
                  {{ formatTime(a.created_at) }}
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <!-- 消融评测报告弹窗（原 NetQAView 评测图表收拢于此） -->
    <el-dialog v-model="ablationVisible" title="Net-Eval 100 题消融实验对比看板" width="900px">
      <AblationChart :rows="evalRows" />
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft } from '@/components/icons'
import OntologySubgraphCard from './OntologySubgraphCard.vue'
import AblationChart from './AblationChart.vue'
import type { AblationRow } from './ablationChart'
import api from '../../services/api'
import { useToastStore } from '../../stores/toast'
import {
  CONCEPT_TYPES,
  RELATION_TYPES,
  ACTION_TYPES,
  AXIOM_WHITELIST,
  getNetqaStatus,
  getNetqaOntologyReport,
  getNetqaNeo4jStats,
  getNetqaPendingRelations,
  reviewNetqaRelation,
  listTboxExtensions,
  proposeTboxExtension,
  reviewTboxExtension,
  curateConcept,
  listTeacherActions,
  publishOntology,
  exportNetqaOntology,
  syncNetqaNeo4j,
  type ConceptType,
  type NetQAPendingRelation,
  type TboxExt,
  type ActionLogRow,
} from '../../services/dualRole'

const props = defineProps<{
  courseId: string
  courseName: string
  isTeacher: boolean
  initialConceptQuery?: string
}>()

const router = useRouter()
const toast = useToastStore()

const activeTab = ref<'overview' | 'review' | 'tbox' | 'actions'>('overview')
const subgraphQuery = ref(props.initialConceptQuery || '拥塞控制')
const activeSubgraphQuery = ref(props.initialConceptQuery || '拥塞控制')
const subgraphHops = ref(2)

const statusSummary = ref({
  chunks: 0,
  concepts: 0,
  relationsTotal: 0,
  relationsActive: 0,
  relationsPending: 0,
})
const reportSummary = ref({
  cqPassed: 0,
  cqTotal: 20,
  cqPartial: 0,
  cqFail: 0,
  violations: 0,
  inferred: 0,
})
const neo4jStats = ref({ connected: false, nodes: 0, relations: 0 })

// Tab 1: Concept curation
const curating = ref(false)
const curateForm = ref<{
  concept_id: string
  concept_type: ConceptType | ''
  status: 'active' | 'pending' | 'rejected' | ''
  aliasesRaw: string
}>({
  concept_id: '',
  concept_type: '',
  status: '',
  aliasesRaw: '',
})

// Tab 2: Pending relations
const pendingLoading = ref(false)
const pendingRelType = ref('')
const pendingRelations = ref<NetQAPendingRelation[]>([])
const reviewingId = ref<string | null>(null)

// Tab 3: T-Box & Publish
const tboxItems = ref<TboxExt[]>([])
const tboxCoreClasses = ref<string[]>([...CONCEPT_TYPES])
const tboxCoreRelations = ref<string[]>([...RELATION_TYPES])
const tboxTopClass = ref('TeachingEntity')
const tboxSubmitting = ref(false)
const tboxForm = ref<{
  kind: 'class' | 'relation'
  code_name: string
  display_name: string
  parent_class: string
  domain_class: string
  range_class: string
  axioms: string[]
  reason: string
  auto_approve: boolean
}>({
  kind: 'class',
  code_name: '',
  display_name: '',
  parent_class: 'TeachingEntity',
  domain_class: '',
  range_class: '',
  axioms: [],
  reason: '',
  auto_approve: true,
})
const publishing = ref(false)
const exportingFmt = ref<'owl' | 'ttl' | null>(null)
const syncingNeo4j = ref(false)

// Tab 4: Action logs
const actionsLoading = ref(false)
const actionFilter = ref('')
const actionLogs = ref<ActionLogRow[]>([])

// Ablation modal
const ablationVisible = ref(false)
const evalRows = ref<AblationRow[]>([])
const EVAL_MODE_ORDER = ['dense', 'hybrid', 'graph', 'contrast', 'scaffold', 'full']

function triggerSubgraphSearch(): void {
  activeSubgraphQuery.value = subgraphQuery.value.trim()
}

function askWithSubgraphQuery(): void {
  router.push({
    path: '/chat',
    query: {
      mode: 'ontology',
      course_id: props.courseId,
      q: `请结合先修机理讲解：${activeSubgraphQuery.value}`,
    },
  })
}

async function loadTopStats(): Promise<void> {
  const [st, rep, neo] = await Promise.allSettled([
    getNetqaStatus(),
    getNetqaOntologyReport(),
    getNetqaNeo4jStats(),
  ])
  if (st.status === 'fulfilled') {
    const corpus = (st.value.corpus as Record<string, number>) || {}
    const onto = (st.value.ontology as Record<string, number>) || {}
    statusSummary.value = {
      chunks: corpus.chunks || 0,
      concepts: onto.concepts || 0,
      relationsTotal: onto.relations_total || 0,
      relationsActive: onto.relations_active || 0,
      relationsPending: onto.relations_pending || 0,
    }
  }
  if (rep.status === 'fulfilled') {
    const r = rep.value as Record<string, any>
    const cq = r.cq || r.cq_summary || {}
    const constraints = r.constraints || r.validation || {}
    const reasoning = r.reasoning || {}
    reportSummary.value = {
      cqPassed: Number(r.cq_passed ?? cq.passed ?? cq.pass ?? 0),
      cqTotal: Number(r.cq_total ?? cq.total ?? 20),
      cqPartial: Number(r.cq_partial ?? cq.partial ?? 0),
      cqFail: Number(r.cq_fail ?? cq.fail ?? 0),
      violations: Number(r.violations_count ?? constraints.total_violations ?? constraints.violations_count ?? 0),
      inferred: Number(r.inferred_count ?? reasoning.inferred_count ?? reasoning.total_inferred ?? r.inferred_total ?? 0),
    }
  }
  if (neo.status === 'fulfilled') {
    const n = neo.value as Record<string, any>
    neo4jStats.value = {
      connected: Boolean(n.connected || n.available || (n.nodes ?? 0) > 0),
      nodes: Number(n.nodes ?? n.concept_nodes ?? 0),
      relations: Number(n.relations ?? n.rel_count ?? 0),
    }
  }
}

async function submitCurateConcept(): Promise<void> {
  const cid = curateForm.value.concept_id.trim()
  if (!cid) return
  curating.value = true
  try {
    const payload: Record<string, unknown> = {}
    if (curateForm.value.concept_type) payload.concept_type = curateForm.value.concept_type
    if (curateForm.value.status) payload.status = curateForm.value.status
    if (curateForm.value.aliasesRaw.trim()) {
      payload.aliases = curateForm.value.aliasesRaw
        .split(/[,，]/)
        .map(s => s.trim())
        .filter(Boolean)
    }
    await curateConcept(cid, payload)
    toast.success(`概念 ${cid} 已更新并刷新索引`)
    await loadTopStats()
  } finally {
    curating.value = false
  }
}

async function loadPendingRelations(): Promise<void> {
  if (!props.isTeacher) return
  pendingLoading.value = true
  try {
    const resp = await getNetqaPendingRelations({
      relation_type: pendingRelType.value || undefined,
      limit: 50,
    })
    pendingRelations.value = resp.items || []
  } finally {
    pendingLoading.value = false
  }
}

async function handleReviewRelation(id: string, action: 'approve' | 'reject' | 'defer'): Promise<void> {
  reviewingId.value = id
  try {
    await reviewNetqaRelation(id, { action })
    toast.success(action === 'approve' ? '已批准并生效' : action === 'reject' ? '已驳回' : '已暂缓')
    await Promise.all([loadPendingRelations(), loadTopStats()])
  } finally {
    reviewingId.value = null
  }
}

async function loadTbox(): Promise<void> {
  if (!props.isTeacher) return
  try {
    const resp = await listTboxExtensions()
    tboxItems.value = resp.items || []
    if (resp.core_classes?.length) tboxCoreClasses.value = resp.core_classes
    if (resp.core_relations?.length) tboxCoreRelations.value = resp.core_relations
    if (resp.top_class) tboxTopClass.value = resp.top_class
  } catch {
    /* handled by interceptor */
  }
}

async function submitTboxProposal(): Promise<void> {
  tboxSubmitting.value = true
  try {
    await proposeTboxExtension({
      kind: tboxForm.value.kind,
      code_name: tboxForm.value.code_name.trim(),
      display_name: tboxForm.value.display_name.trim(),
      reason: tboxForm.value.reason.trim() || undefined,
      parent_class: tboxForm.value.kind === 'class' ? tboxForm.value.parent_class : undefined,
      domain_class: tboxForm.value.kind === 'relation' && tboxForm.value.domain_class ? tboxForm.value.domain_class : undefined,
      range_class: tboxForm.value.kind === 'relation' && tboxForm.value.range_class ? tboxForm.value.range_class : undefined,
      axioms: tboxForm.value.kind === 'relation' ? tboxForm.value.axioms : undefined,
      auto_approve: tboxForm.value.auto_approve,
    })
    toast.success('T-Box 扩展提议已提交')
    tboxForm.value.code_name = ''
    tboxForm.value.display_name = ''
    tboxForm.value.reason = ''
    await loadTbox()
  } finally {
    tboxSubmitting.value = false
  }
}

async function handleReviewTbox(id: string, action: 'approve' | 'reject'): Promise<void> {
  await reviewTboxExtension(id, action)
  toast.success(action === 'approve' ? '已批准扩展' : '已拒绝扩展')
  await loadTbox()
}

async function handlePublishOntology(): Promise<void> {
  publishing.value = true
  try {
    await publishOntology()
    toast.success('本体已通过校验并完成 OWL 导出与 Neo4j 同步')
    await loadTopStats()
  } finally {
    publishing.value = false
  }
}

async function downloadOwl(fmt: 'owl' | 'ttl'): Promise<void> {
  exportingFmt.value = fmt
  try {
    const data = await exportNetqaOntology(fmt)
    const blob = data instanceof Blob ? data : new Blob([JSON.stringify(data, null, 2)], { type: 'text/plain;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `netqa_ontology.${fmt}`
    a.click()
    URL.revokeObjectURL(url)
    toast.success(`已导出 netqa_ontology.${fmt}`)
  } finally {
    exportingFmt.value = null
  }
}

async function handleSyncNeo4j(): Promise<void> {
  syncingNeo4j.value = true
  try {
    await syncNetqaNeo4j()
    toast.success('Neo4j 图数据库同步完成')
    await loadTopStats()
  } finally {
    syncingNeo4j.value = false
  }
}

async function loadActions(): Promise<void> {
  if (!props.isTeacher) return
  actionsLoading.value = true
  try {
    const resp = await listTeacherActions({
      action_type: actionFilter.value || undefined,
      limit: 50,
    })
    actionLogs.value = resp.items || []
  } finally {
    actionsLoading.value = false
  }
}

async function openAblationModal(): Promise<void> {
  ablationVisible.value = true
  if (!evalRows.value.length) {
    try {
      const { data } = await api.get<Record<string, AblationRow> | AblationRow[]>('/experimental/netqa/eval/results')
      if (Array.isArray(data)) {
        evalRows.value = data
      } else if (data && typeof data === 'object') {
        const ordered = EVAL_MODE_ORDER.map((m) => data[m]).filter((r): r is AblationRow => Boolean(r))
        evalRows.value = ordered.length ? ordered : Object.values(data).filter((r): r is AblationRow => Boolean(r))
      } else {
        evalRows.value = []
      }
    } catch {
      evalRows.value = []
    }
  }
}

function formatTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

watch(activeTab, (tab) => {
  if (tab === 'review' && pendingRelations.value.length === 0) void loadPendingRelations()
  if (tab === 'tbox' && tboxItems.value.length === 0) void loadTbox()
  if (tab === 'actions' && actionLogs.value.length === 0) void loadActions()
})

onMounted(() => {
  void loadTopStats()
  if (props.isTeacher) {
    void loadPendingRelations()
    void loadTbox()
  }
})
</script>
