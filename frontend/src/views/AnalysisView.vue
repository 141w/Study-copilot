<template>
  <div class="max-w-5xl mx-auto px-6 py-8">
    <!-- 教师视角：班级学情与提问知识点分析看板 -->
    <template v-if="authStore.isTeacher">
      <div class="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div>
          <h1 class="text-2xl font-semibold text-[var(--text-primary)]">班级学情看板</h1>
          <p class="text-xs text-[var(--text-muted)] mt-1">
            基于教学本体实体链接与测验错题聚合，量化呈现全班提问热点与双维薄弱点预警
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <el-input
            v-model="teacherClassFilter"
            size="small"
            clearable
            placeholder="按班级筛选（留空全部）"
            class="w-44"
            @keyup.enter="loadTeacherAnalytics"
            @clear="loadTeacherAnalytics"
          />
          <el-radio-group v-model="teacherDays" size="small" @change="loadTeacherAnalytics">
            <el-radio-button :value="7">近 7 天</el-radio-button>
            <el-radio-button :value="30">近 30 天</el-radio-button>
            <el-radio-button :value="90">近 90 天</el-radio-button>
          </el-radio-group>
          <el-button size="small" :loading="teacherLoading" @click="loadTeacherAnalytics">
            刷新看板
          </el-button>
        </div>
      </div>

      <div class="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
        <div class="card p-4">
          <span class="text-xs text-[var(--text-muted)]">统计周期提问总数</span>
          <div class="text-2xl font-bold tabular-nums text-[var(--text-primary)] mt-1">
            {{ teacherQaStats?.total_questions ?? 0 }}
          </div>
        </div>
        <div class="card p-4">
          <span class="text-xs text-[var(--text-muted)]">涉及本体概念数</span>
          <div class="text-2xl font-bold tabular-nums text-[var(--text-primary)] mt-1">
            {{ teacherQaStats?.by_concept?.length ?? 0 }}
          </div>
        </div>
        <div class="card p-4">
          <span class="text-xs text-[var(--text-muted)]">高频错题数</span>
          <div class="text-2xl font-bold tabular-nums text-[var(--color-error)] mt-1">
            {{ teacherWrongItems.length }}
          </div>
        </div>
        <div class="card p-4">
          <span class="text-xs text-[var(--text-muted)]">薄弱知识点预警</span>
          <div class="text-2xl font-bold tabular-nums text-[var(--color-warning)] mt-1">
            {{ teacherWeakAlerts.length }}
          </div>
        </div>
      </div>

      <SkeletonList v-if="teacherLoading && !teacherQaStats" variant="blocks" :count="2" />

      <div v-else class="space-y-6">
        <!-- 双维薄弱点预警清单 -->
        <div class="card overflow-hidden">
          <div class="px-5 py-3.5 border-b border-[var(--border-default)] flex items-center justify-between bg-[var(--bg-secondary)]">
            <h2 class="text-sm font-semibold text-[var(--text-primary)]">
              双维薄弱知识点预警（测验错误率 × 提问频次）
            </h2>
            <span class="text-xs text-[var(--text-muted)]">建议课堂重点补讲清单</span>
          </div>
          <div v-if="teacherWeakAlerts.length === 0" class="py-8 text-center text-xs text-[var(--text-muted)]">
            当前周期暂无薄弱点预警数据
          </div>
          <div v-else class="divide-y divide-[var(--border-default)]">
            <div
              v-for="item in teacherWeakAlerts"
              :key="item.concept_id"
              class="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 hover:bg-[var(--bg-hover)] transition-colors"
            >
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <span class="font-medium text-sm text-[var(--text-primary)]">{{ item.name }}</span>
                  <span class="text-[11px] px-2 py-0.5 rounded bg-[var(--bg-tertiary)] text-[var(--text-secondary)]">
                    {{ item.chapter || '未分章' }}
                  </span>
                </div>
                <div class="text-xs text-[var(--text-muted)] mt-1 flex flex-wrap gap-3">
                  <span>错误率：<strong class="text-[var(--color-error)]">{{ item.error_rate }}%</strong> ({{ item.wrong_count }}/{{ item.total_count }})</span>
                  <span>提问频次：<strong class="text-[var(--text-primary)]">{{ item.ask_count }}</strong> 次</span>
                </div>
              </div>
              <div class="flex items-center gap-3 shrink-0">
                <span
                  class="text-xs font-semibold tabular-nums px-2.5 py-1 rounded-full"
                  :class="item.alert_score >= 70
                    ? 'bg-[var(--color-error-light)] text-[var(--color-error)]'
                    : 'bg-[var(--bg-secondary)] text-[var(--text-primary)] border border-[var(--border-default)]'"
                >
                  预警分 {{ item.alert_score }}
                </span>
                <el-button
                  size="small"
                  plain
                  @click="jumpToConceptKg(item.name)"
                >
                  看先修图谱
                </el-button>
              </div>
            </div>
          </div>
        </div>

        <!-- 提问知识点章节分布 + 高频概念热力 -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div class="card p-5">
            <h2 class="text-sm font-semibold text-[var(--text-primary)] mb-4">提问知识点 · 章节热度分布</h2>
            <div v-if="!teacherQaStats?.by_chapter?.length" class="py-8 text-center text-xs text-[var(--text-muted)]">
              暂无章节提问统计
            </div>
            <div v-else class="space-y-3">
              <div v-for="ch in teacherQaStats.by_chapter" :key="ch.chapter" class="space-y-1">
                <div class="flex items-center justify-between text-xs">
                  <span class="text-[var(--text-primary)] truncate">{{ ch.chapter }}</span>
                  <span class="tabular-nums text-[var(--text-muted)]">{{ ch.count }} 次</span>
                </div>
                <div class="h-2 bg-[var(--bg-tertiary)] rounded-full overflow-hidden">
                  <div
                    class="h-full bg-[var(--color-primary)] rounded-full"
                    :style="{ width: `${Math.max(6, Math.round((ch.count / maxChapterCount) * 100))}%` }"
                  />
                </div>
              </div>
            </div>
          </div>

          <div class="card p-5">
            <h2 class="text-sm font-semibold text-[var(--text-primary)] mb-4">提问高频本体概念 Top 10</h2>
            <div v-if="!teacherQaStats?.by_concept?.length" class="py-8 text-center text-xs text-[var(--text-muted)]">
              暂无概念提问统计
            </div>
            <div v-else class="space-y-2.5">
              <div
                v-for="c in teacherQaStats.by_concept.slice(0, 10)"
                :key="c.concept_id"
                class="flex items-center justify-between gap-2 text-xs p-2 rounded-lg bg-[var(--bg-secondary)] cursor-pointer hover:bg-[var(--bg-hover)]"
                @click="jumpToConceptKg(c.name)"
              >
                <div class="min-w-0">
                  <span class="font-medium text-[var(--text-primary)]">{{ c.name }}</span>
                  <span class="text-[var(--text-muted)] ml-2">{{ c.chapter }}</span>
                </div>
                <span class="tabular-nums font-semibold text-[var(--text-primary)] shrink-0">{{ c.count }} 次</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 班级高频错题排行 -->
        <div class="card overflow-hidden">
          <div class="px-5 py-3.5 border-b border-[var(--border-default)] bg-[var(--bg-secondary)]">
            <h2 class="text-sm font-semibold text-[var(--text-primary)]">班级高频错题排行</h2>
          </div>
          <div v-if="teacherWrongItems.length === 0" class="py-8 text-center text-xs text-[var(--text-muted)]">
            当前周期暂无高频错题记录
          </div>
          <div v-else class="divide-y divide-[var(--border-default)]">
            <div
              v-for="w in teacherWrongItems"
              :key="w.quiz_id"
              class="px-5 py-3 flex items-start justify-between gap-3 text-sm"
            >
              <div class="min-w-0">
                <p class="text-[var(--text-primary)]">{{ w.question }}</p>
                <div class="text-xs text-[var(--text-muted)] mt-1">
                  题型：{{ w.question_type === 'choice' ? '选择题' : '简答题' }}
                  <span v-if="w.concept_ids?.length"> · 关联概念：{{ w.concept_ids.join(', ') }}</span>
                </div>
              </div>
              <span class="shrink-0 text-xs font-semibold px-2.5 py-0.5 rounded-full bg-[var(--color-error-light)] text-[var(--color-error)]">
                错 {{ w.wrong_count }} 次
              </span>
            </div>
          </div>
        </div>
      </div>
    </template>

    <!-- 学生视角（保持既有结构并新增「提问档案」Tab） -->
    <template v-else>
    <div class="flex items-center justify-between mb-8">
      <h1 class="text-2xl font-semibold text-[var(--text-primary)]">学习分析</h1>
      <el-button
        :loading="pageLoading"
        size="small"
        class="!rounded-lg"
        @click="refreshData(true)"
      >
        <el-icon v-if="!pageLoading" class="mr-1.5"><TrendCharts /></el-icon>
        刷新数据
      </el-button>
    </div>

    <!-- 学习总览指标卡片 -->
    <div class="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
      <div class="card p-4 flex flex-col justify-between">
        <span class="text-xs font-medium text-[var(--text-muted)]">学习文档</span>
        <div class="mt-2 flex items-baseline gap-1">
          <span class="text-2xl font-bold tabular-nums text-[var(--text-primary)]">
            {{ documentStore.documents.length }}
          </span>
          <span class="text-xs text-[var(--text-muted)]">篇</span>
        </div>
      </div>
      <div class="card p-4 flex flex-col justify-between">
        <span class="text-xs font-medium text-[var(--text-muted)]">AI 问答</span>
        <div class="mt-2 flex items-baseline gap-1">
          <span class="text-2xl font-bold tabular-nums text-[var(--text-primary)]">
            {{ chatStore.sessions.length }}
          </span>
          <span class="text-xs text-[var(--text-muted)]">次会话</span>
        </div>
      </div>
      <div class="card p-4 flex flex-col justify-between">
        <span class="text-xs font-medium text-[var(--text-muted)]">做题练习</span>
        <div class="mt-2 flex items-baseline gap-1">
          <span class="text-2xl font-bold tabular-nums text-[var(--text-primary)]">
            {{ quizStore.knowledgeStats.total_quizzes }}
          </span>
          <span class="text-xs text-[var(--text-muted)]">道</span>
        </div>
      </div>
      <div class="card p-4 flex flex-col justify-between">
        <span class="text-xs font-medium text-[var(--text-muted)]">练习正确率</span>
        <div class="mt-2 flex items-baseline gap-1">
          <span
            class="text-2xl font-bold tabular-nums"
            :class="accuracyColor(quizStore.knowledgeStats.accuracy_rate)"
          >
            {{ quizStore.knowledgeStats.total_quizzes > 0 ? `${quizStore.knowledgeStats.accuracy_rate}%` : '--' }}
          </span>
        </div>
      </div>
    </div>

    <!-- Tabs（P2-5：el-tabs 替换手写按钮） -->
    <el-tabs v-model="activeTab" class="mb-6">
      <el-tab-pane label="做题历史" name="history" />
      <el-tab-pane label="统计概览" name="stats" />
      <el-tab-pane label="提问档案" name="qa-archive" />
      <el-tab-pane label="课堂学习" name="classroom" />
    </el-tabs>

    <!-- History Tab -->
    <div v-if="activeTab === 'history'">
      <!-- 首载骨架屏（匹配分组卡片形状），避免空态闪烁 -->
      <SkeletonList v-if="pageLoading && history.length === 0" variant="blocks" :count="2" />
      <div v-else-if="history.length === 0" class="text-center text-[var(--text-muted)] py-12">
        <el-icon class="w-16 h-16 mx-auto mb-4"><Document /></el-icon>
        <p class="text-[var(--text-muted)]">暂无做题记录</p>
        <p class="text-sm mt-1 text-[var(--text-muted)]">完成第一份练习后，这里会按日期汇总你的做题记录</p>
        <el-button type="primary" @click="$router.push('/quiz')" class="mt-4">开始练习</el-button>
      </div>

      <div v-else class="space-y-4">
        <div
          v-for="(group, idx) in history"
          :key="idx"
          class="card p-4"
        >
          <div class="flex items-center justify-between mb-3">
            <div>
              <span class="font-medium text-[var(--text-primary)]">{{ group.date }}</span>
              <span class="text-sm text-[var(--text-muted)] ml-3">
                {{ group.count }} 道题
              </span>
            </div>
            <span
              class="text-sm font-medium"
              :class="group.correct_rate >= 70 ? 'text-[var(--color-success)]' : group.correct_rate >= 40 ? 'text-[var(--color-warning)]' : 'text-[var(--color-error)]'"
            >
              正确率: {{ group.correct_rate }}%
            </span>
          </div>

          <div class="space-y-3">
            <div
              v-for="item in group.items"
              :key="item.quiz_id + '-' + item.submitted_at"
              class="p-3 bg-[var(--bg-secondary)] rounded-lg border-l-4"
              :class="item.is_correct
                ? 'border-[var(--color-success)]'
                : 'border-[var(--color-error)]'"
            >
              <div class="flex items-start justify-between gap-3">
                <p class="text-sm font-medium text-[var(--text-primary)] flex-1">
                  {{ item.question }}
                </p>
                <span
                  class="shrink-0 text-xs px-2 py-0.5 rounded-full"
                  :class="item.is_correct
                    ? 'bg-[var(--color-success)]/10 text-[var(--color-success)]'
                    : 'bg-[var(--color-error)]/10 text-[var(--color-error)]'"
                >
                  {{ item.is_correct ? '正确' : '错误' }}
                </span>
              </div>

              <!-- 选择题：完整选项列表 + 正确/你的选择高亮 -->
              <div
                v-if="item.question_type === 'choice' && item.options?.length"
                class="mt-2 space-y-1"
              >
                <div
                  v-for="(opt, oi) in item.options"
                  :key="oi"
                  class="flex items-start gap-2 px-2 py-1 rounded text-sm"
                  :class="OPTION_LETTERS[oi] === (item.correct_answer || '').toUpperCase()
                    ? 'bg-[var(--color-success)]/10 text-[var(--color-success)]'
                    : OPTION_LETTERS[oi] === (item.user_answer || '').toUpperCase()
                      ? 'bg-[var(--color-error)]/10 text-[var(--color-error)]'
                      : 'text-[var(--text-secondary)]'"
                >
                  <span class="font-medium shrink-0">{{ OPTION_LETTERS[oi] }}.</span>
                  <span class="flex-1">{{ stripOptionLabel(opt) }}</span>
                  <span
                    v-if="OPTION_LETTERS[oi] === (item.correct_answer || '').toUpperCase()"
                    class="text-xs shrink-0"
                  >正确</span>
                  <span
                    v-else-if="OPTION_LETTERS[oi] === (item.user_answer || '').toUpperCase()"
                    class="text-xs shrink-0"
                  >你的选择</span>
                </div>
              </div>

              <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--text-muted)]">
                <span>你的答案: {{ formatHistoryAnswer(item, item.user_answer) || '—' }}</span>
                <span v-if="!item.is_correct">
                  正确答案: {{ formatHistoryAnswer(item, item.correct_answer) }}
                </span>
                <span>{{ formatSubmittedAt(item.submitted_at) }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Stats Tab -->
    <div v-else-if="activeTab === 'stats'">
      <div v-if="pageLoading && quizStore.knowledgeStats.total_quizzes === 0" class="space-y-6">
        <SkeletonList variant="rows" :count="3" />
      </div>

      <template v-else>
        <!-- Knowledge Stats -->
        <div class="card p-6 mb-8">
          <h2 class="font-semibold text-[var(--text-primary)] mb-4">整体掌握情况</h2>

          <div v-if="quizStore.knowledgeStats.total_quizzes === 0" class="text-center py-8">
            <el-icon class="w-16 h-16 mx-auto mb-4 text-[var(--text-muted)]"><TrendCharts /></el-icon>
            <p class="text-[var(--text-muted)] mb-4">暂无统计数据</p>
            <p class="text-sm text-[var(--text-muted)]">完成一些练习后，这里会显示你的学习分析</p>
            <el-button type="primary" @click="$router.push('/quiz')" class="mt-4">
              开始练习
            </el-button>
          </div>

        <!-- P3-8：移动端单列回退显式声明（§4.7） -->
        <div v-else class="grid grid-cols-1 sm:grid-cols-3 gap-6">
          <div class="text-center">
            <!-- 精修（批次3）：tabular-nums 防统计数字宽度抖动 -->
            <div class="text-3xl font-semibold tabular-nums text-[var(--color-primary)]">{{ quizStore.knowledgeStats.total_quizzes }}</div>
            <div class="text-sm text-[var(--text-muted)] mt-1">总做题数</div>
          </div>

          <div class="text-center">
            <div class="text-3xl font-semibold tabular-nums text-[var(--color-primary)]">{{ quizStore.knowledgeStats.correct_count }}</div>
            <div class="text-sm text-[var(--text-muted)] mt-1">正确数</div>
          </div>

          <div class="text-center">
            <div class="text-3xl font-semibold tabular-nums" :class="accuracyColor(quizStore.knowledgeStats.accuracy_rate)">
              {{ quizStore.knowledgeStats.accuracy_rate }}%
            </div>
            <div class="text-sm text-[var(--text-muted)] mt-1">正确率</div>
          </div>
        </div>

        <!-- Progress Bar -->
        <div v-if="quizStore.knowledgeStats.total_quizzes > 0" class="mt-6">
          <div class="h-2 bg-[var(--bg-tertiary)] rounded-full overflow-hidden">
            <!-- P5-4：进度条从 0 生长动画 -->
            <div
              class="h-full bg-gradient-to-r from-[var(--color-brand-from)] to-[var(--color-brand-to)] grow-bar"
              :style="{ '--target-w': `${quizStore.knowledgeStats.accuracy_rate}%` }"
            ></div>
          </div>
        </div>
      </div>

      <!-- Weak Areas -->
      <div class="card">
        <div class="p-4 border-b border-[var(--border-default)]">
          <h2 class="font-semibold text-[var(--text-primary)]">知识点掌握情况</h2>
        </div>

        <div class="p-6">
          <div v-if="quizStore.weakAreas.length === 0" class="text-center text-[var(--text-muted)] py-8">
            <el-icon class="w-12 h-12 mx-auto mb-3"><CircleCheck /></el-icon>
            <p>暂无数据分析，请先完成一些练习</p>
          </div>

          <div v-else class="space-y-4">
            <div
              v-for="area in quizStore.weakAreas"
              :key="area.topic"
              class="p-4 rounded-lg border border-[var(--border-default)]"
            >
              <div class="flex items-center justify-between mb-3">
                <div>
                  <span class="font-medium text-[var(--text-primary)]">{{ area.topic }}</span>
                  <span class="text-sm text-[var(--text-muted)] ml-2">
                    ({{ area.wrong_count }}/{{ area.total_count }} 错误)
                  </span>
                </div>
                <span
                  class="text-sm font-medium"
                  :class="accuracyColor(area.accuracy_rate)"
                >
                  {{ area.accuracy_rate }}%
                </span>
              </div>

              <div class="h-2 bg-[var(--bg-tertiary)] rounded-full overflow-hidden mb-3">
                <div
                  class="h-full grow-bar"
                  :class="area.accuracy_rate < 50 ? 'bg-[var(--color-error)]' : area.accuracy_rate < 70 ? 'bg-[var(--color-warning)]' : 'bg-[var(--color-success)]'"
                  :style="{ '--target-w': `${area.accuracy_rate}%` }"
                ></div>
              </div>
            </div>
          </div>
        </div>
      </div>

        <!-- Analyze Button -->
        <div class="mt-8 text-center">
          <el-button type="primary" :loading="quizStore.analyzing" @click="analyzeWeakness">
            {{ quizStore.analyzing ? '分析中...' : '重新分析错题' }}
          </el-button>
        </div>
      </template>
    </div>

    <!-- Student QA Archive Tab（个人提问知识点档案） -->
    <div v-else-if="activeTab === 'qa-archive'">
      <SkeletonList v-if="qaArchiveLoading && !qaArchive" variant="blocks" :count="2" />
      <div v-else-if="!qaArchive || qaArchive.by_chapter.length === 0" class="text-center py-12 text-[var(--text-muted)]">
        <p>暂无课程本体提问档案</p>
        <p class="text-xs mt-1">在「AI 问答 → 课程本体」中提问后，这里会自动按章节归类你的历史提问</p>
        <el-button
          type="primary"
          plain
          class="mt-4"
          @click="$router.push({ path: '/chat', query: { mode: 'ontology' } })"
        >
          去课程本体问答
        </el-button>
      </div>
      <div v-else class="space-y-4" data-test="student-qa-archive">
        <div class="text-xs text-[var(--text-muted)]">
          累计记录 {{ qaArchive.total }} 条课程提问，已按《计算机网络》章节自动归类
        </div>
        <div
          v-for="group in qaArchive.by_chapter"
          :key="group.chapter"
          class="card p-4 space-y-2.5"
        >
          <div class="flex items-center justify-between border-b border-[var(--border-default)] pb-2">
            <span class="font-semibold text-sm text-[var(--text-primary)]">{{ group.chapter }}</span>
            <span class="text-xs text-[var(--text-muted)] tabular-nums">{{ group.count }} 条提问</span>
          </div>
          <div class="space-y-2">
            <div
              v-for="(q, qi) in group.questions"
              :key="qi"
              class="p-2.5 rounded-lg bg-[var(--bg-secondary)] flex items-center justify-between gap-3 text-sm"
            >
              <span class="text-[var(--text-primary)]">{{ q.query }}</span>
              <span class="text-[11px] text-[var(--text-muted)] shrink-0 tabular-nums">
                {{ q.created_at ? formatDate(q.created_at) : '' }}
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Classroom Learning Tab（AI 互动课堂） -->
    <div v-else-if="activeTab === 'classroom'">
      <div v-if="classroomLoading" class="text-center py-12">
        <SkeletonList variant="blocks" :count="2" />
      </div>
      <div v-else-if="classrooms.length === 0" class="text-center py-12 text-[var(--text-muted)]">
        <el-icon class="w-16 h-16 mx-auto mb-4"><VideoPlay /></el-icon>
        <p>暂无课堂记录</p>
        <p class="text-xs mt-1">从课程或文档页面生成课堂后，这里会显示你的课堂视图</p>
        <el-button type="primary" plain @click="$router.push('/courses')" class="mt-4">去课程空间</el-button>
      </div>
      <div v-else class="space-y-4">
        <div
          v-for="c in classrooms"
          :key="c.course_id"
          class="card p-5 hover:border-[var(--border-hover)] transition-colors"
        >
          <div class="flex items-start gap-4">
            <div class="w-12 h-12 rounded-xl bg-[var(--color-primary-light)] flex items-center justify-center flex-shrink-0">
              <el-icon class="text-[var(--color-primary)] text-xl"><VideoPlay /></el-icon>
            </div>
            <div class="flex-1 min-w-0">
              <div class="flex items-center justify-between gap-2">
                <h3 class="font-medium text-[var(--text-primary)] truncate">{{ c.title }}</h3>
                <span class="text-[11px] px-2 py-0.5 rounded-full bg-[var(--color-success-light)] text-[var(--color-success)] font-medium flex-shrink-0">
                  可进入
                </span>
              </div>
              <p class="text-xs text-[var(--text-muted)] mt-1">{{ formatDate(c.created_at) }}</p>
              <div class="flex gap-2 mt-3">
                <el-button v-if="c.url" size="small" type="primary" @click="openUrl(c.url)">
                  <el-icon class="mr-1"><Link /></el-icon>
                  进入课堂
                </el-button>
                <el-button v-if="c.url" size="small" @click="copyUrl(c.url)">
                  复制链接
                </el-button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
    </template>
  </div>
</template>

<script setup lang="ts">
// defineOptions 是编译器宏，无需导入
defineOptions({ name: 'AnalysisView' })

import { ref, computed, onMounted, onActivated, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { useCourseStore } from '../stores/course'
import { useQuizStore } from '../stores/quiz'
import type { QuizHistoryItem } from '../stores/quiz'
import { useDocumentStore } from '../stores/document'
import { useChatStore } from '../stores/chat'
import { useClassroomStore } from '../stores/classroom'
import { TrendCharts, Document, CircleCheck, VideoPlay, Link } from '@/components/icons'
import SkeletonList from '../components/common/SkeletonList.vue'
import { useToastStore } from '../stores/toast'
import {
  getTeacherQuestionConcepts,
  getTeacherWrongQuestions,
  getTeacherWeakAlerts,
  getStudentQaArchive,
  type QuestionConceptsResp,
  type WrongRankResp,
  type WeakAlertsResp,
  type QaArchiveResp,
} from '../services/dualRole'

const router = useRouter()
const authStore = useAuthStore()
const courseStore = useCourseStore()
const toast = useToastStore()
const classroomStore = useClassroomStore()
const documentStore = useDocumentStore()
const chatStore = useChatStore()

// P1-5：数据源统一收敛到 quiz store（原直连 3 个 api.get，
// 且 quizStore.fetchQuizHistory 已存在却未使用）
const quizStore = useQuizStore()
const activeTab = ref<'history' | 'stats' | 'qa-archive' | 'classroom'>('history')
const pageLoading = ref(false)

// 教师班级学情看板状态
const teacherLoading = ref(false)
const teacherClassFilter = ref('')
const teacherDays = ref(30)
const teacherQaStats = ref<QuestionConceptsResp | null>(null)
const teacherWrongItems = ref<WrongRankResp['items']>([])
const teacherWeakAlerts = ref<WeakAlertsResp['items']>([])
const maxChapterCount = computed(() => {
  const counts = (teacherQaStats.value?.by_chapter || []).map(c => c.count)
  return Math.max(1, ...counts)
})

// 学生个人提问档案
const qaArchiveLoading = ref(false)
const qaArchive = ref<QaArchiveResp | null>(null)

async function loadTeacherAnalytics(): Promise<void> {
  if (!authStore.isTeacher) return
  teacherLoading.value = true
  try {
    const params = {
      class_name: teacherClassFilter.value.trim() || undefined,
      days: teacherDays.value,
    }
    const [qaRes, wrongRes, alertRes] = await Promise.allSettled([
      getTeacherQuestionConcepts(params),
      getTeacherWrongQuestions(params),
      getTeacherWeakAlerts(params),
    ])
    if (qaRes.status === 'fulfilled') teacherQaStats.value = qaRes.value
    if (wrongRes.status === 'fulfilled') teacherWrongItems.value = wrongRes.value.items || []
    if (alertRes.status === 'fulfilled') teacherWeakAlerts.value = alertRes.value.items || []
  } finally {
    teacherLoading.value = false
  }
}

async function loadStudentQaArchive(): Promise<void> {
  if (!authStore.isStudent || !authStore.isAuthenticated) return
  qaArchiveLoading.value = true
  try {
    qaArchive.value = await getStudentQaArchive()
  } catch {
    /* 拦截器处理 */
  } finally {
    qaArchiveLoading.value = false
  }
}

function jumpToConceptKg(conceptName: string): void {
  const netCourse = courseStore.courses.find(
    c => c.ontology_engine === 'netqa_v2_ed8' || c.name.includes('计算机网络')
  )
  if (netCourse) {
    router.push({
      path: `/courses/${netCourse.id}/kg`,
      query: { engine: 'netqa_v2_ed8', concept: conceptName, name: netCourse.name },
    })
  } else {
    router.push('/courses')
  }
}

// AI 互动课堂数据（通过 store 管理）
const classroomLoading = computed(() => classroomStore.loading)
const classrooms = computed(() => classroomStore.classrooms)

interface HistoryGroup {
  date: string
  timestamp: number
  items: QuizHistoryItem[]
  count: number
  correct_rate: number
}

// 做题历史：从 store 的 quizResults 分组计算（视图只负责展示）
const history = computed<HistoryGroup[]>(() => {
  const results = Array.isArray(quizStore.quizResults) ? quizStore.quizResults : []
  const grouped: Record<string, { items: QuizHistoryItem[]; count: number; correct: number; maxTimestamp: number }> = {}
  for (const r of results) {
    if (!r) continue
    const rawDate = r.submitted_at ? new Date(r.submitted_at.replace(' ', 'T')) : new Date()
    const ts = isNaN(rawDate.getTime()) ? 0 : rawDate.getTime()
    const date = isNaN(rawDate.getTime()) ? '未知日期' : rawDate.toLocaleDateString('zh-CN')
    if (!grouped[date]) {
      grouped[date] = { items: [], count: 0, correct: 0, maxTimestamp: ts }
    }
    grouped[date].items.push(r)
    grouped[date].count++
    if (ts > grouped[date].maxTimestamp) {
      grouped[date].maxTimestamp = ts
    }
    if (r.is_correct) grouped[date].correct++
  }
  return Object.entries(grouped)
    .map(([date, data]) => ({
      date,
      timestamp: data.maxTimestamp,
      items: data.items,
      count: data.count,
      correct_rate: Math.round((data.correct / data.count) * 100)
    }))
    .sort((a, b) => b.timestamp - a.timestamp)
})

async function analyzeWeakness(): Promise<void> {
  try {
    await quizStore.analyzeWrongAnswers()
  } catch (error) {
    console.error('Failed to analyze:', error)
  }
}

function accuracyColor(rate: number): string {
  if (rate < 50) return 'text-[var(--color-error)]'
  if (rate < 70) return 'text-[var(--color-warning)]'
  return 'text-[var(--color-success)]'
}

const OPTION_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F']

function stripOptionLabel(text: string): string {
  let t = (text || '').trim()
  t = t.replace(/^选项\s*[A-Fa-f]\s*[.、．,，:：)）]?\s*/, '')
  t = t.replace(/^[（(][A-Fa-f][）)]\s*[.、．:：]?\s*/, '')
  t = t.replace(/^[A-Fa-f]\s*[.、．,，:：)）]\s*/, '')
  t = t.replace(/^[A-Fa-f](?=\s|$)\s+/, '')
  return t.trim() || (text || '').trim()
}

function formatHistoryAnswer(
  item: { question_type?: string | null; options?: string[] | null },
  answer: string
): string {
  if (!answer) return ''
  if (item.question_type !== 'choice' || !item.options?.length) return answer
  const idx = OPTION_LETTERS.indexOf(answer.toUpperCase())
  if (idx === -1 || !item.options[idx]) return answer
  return `${OPTION_LETTERS[idx]}. ${stripOptionLabel(item.options[idx])}`
}

function formatSubmittedAt(raw: string): string {
  if (!raw) return ''
  const d = new Date(String(raw).replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return raw
  return d.toLocaleString()
}

// ── AI 互动课堂数据 ─────────────────────────────────────────────────────────

async function loadClassrooms(): Promise<void> {
  await classroomStore.fetchClassrooms()
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString('zh-CN', {
      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
    })
  }
  catch {
    return iso
  }
}

function openUrl(url: string): void {
  window.open(url, '_blank')
}

async function copyUrl(url: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(url)
    toast.success('链接已复制')
  }
  catch {
    toast.error('复制失败')
  }
}

// 监听 tab 切换：进入课堂学习 / 提问档案时自动加载
watch(activeTab, (tab) => {
  if (tab === 'classroom' && classrooms.value.length === 0 && !classroomLoading.value) {
    loadClassrooms()
  }
  if (tab === 'qa-archive' && !qaArchive.value && !qaArchiveLoading.value) {
    void loadStudentQaArchive()
  }
})

onMounted(() => {
  if (authStore.isTeacher) {
    void courseStore.fetchCourses()
    void loadTeacherAnalytics()
  } else {
    refreshData(true)
  }
})

onActivated(() => {
  if (authStore.isTeacher) {
    void loadTeacherAnalytics()
  } else {
    refreshData(true)
  }
})

async function refreshData(force = false): Promise<void> {
  pageLoading.value = true
  try {
    // 学习指标、做题历史与分析数据并行加载
    await Promise.allSettled([
      quizStore.fetchQuizHistory(force),
      quizStore.fetchKnowledgeStats(),
      quizStore.analyzeWrongAnswers(),
      documentStore.fetchDocuments(),
      chatStore.fetchSessions()
    ])
  } finally {
    pageLoading.value = false
  }
}
</script>

<style scoped>
/* P5-4：进度条从 0 生长（0.8s ease-out；数据加载完成即播一次，不循环） */
.grow-bar {
  width: 0;
  animation: grow-to-target 0.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}
@keyframes grow-to-target {
  to { width: var(--target-w, 0%); }
}
/* §6.B：减少动态偏好下直接到位 */
@media (prefers-reduced-motion: reduce) {
  .grow-bar {
    animation: none;
    width: var(--target-w, 0%);
  }
}
</style>
