<script setup>
/** 管理员工作台：展示核心指标、近 7 天提问趋势、知识分类与最新文档。 */
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import echarts from '../utils/echarts'
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Database,
  FileText,
  FolderOpen,
  Layers,
  MessageCircle,
  RefreshCw,
  ServerCog,
  Upload,
  Users,
} from 'lucide-vue-next'

import { dashboardApi } from '../api'
import BaseChart from '../components/BaseChart.vue'
import { authStore } from '../stores/auth'
import { formatDateTime, formatNumber, greetingByHour, relativeTime } from '../utils/format'

const data = ref(null)
const loading = ref(true)
const errorMessage = ref('')
const palette = ['#168b77', '#e99a4b', '#5487ad', '#d86161', '#9b8bc4', '#b0bd55', '#3ca6b8']

const greeting = computed(() => greetingByHour())
const todayLabel = computed(() => new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' }).format(new Date()))

const metricCards = computed(() => {
  const metrics = data.value?.metrics || {}
  return [
    { label: '知识文档', value: metrics.document_count || 0, note: `${metrics.ready_document_count || 0} 篇已完成向量化`, icon: FileText, tone: 'teal' },
    { label: '知识片段', value: metrics.chunk_count || 0, note: '由已就绪文档切分而来', icon: Layers, tone: 'blue' },
    { label: '累计提问', value: metrics.question_count || 0, note: `今日新增 ${metrics.today_questions || 0} 次提问`, icon: MessageCircle, tone: 'amber' },
    { label: '注册用户', value: metrics.user_count || 0, note: `近 7 天 ${metrics.active_user_count || 0} 人活跃`, icon: Users, tone: 'rose' },
  ]
})

const trendTotal = computed(() => (data.value?.question_trend || []).reduce((sum, item) => sum + item.count, 0))
const peakDay = computed(() => {
  const items = data.value?.question_trend || []
  return items.reduce((best, item) => (item.count > (best?.count || 0) ? item : best), null)
})

const trendOption = computed(() => {
  const items = data.value?.question_trend || []
  return {
    animationDuration: 800,
    animationEasing: 'cubicOut',
    grid: { left: 8, right: 18, top: 25, bottom: 5, containLabel: true },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#12302d',
      borderWidth: 0,
      padding: [9, 13],
      textStyle: { color: '#f1f8f4', fontSize: 12 },
      axisPointer: { type: 'line', lineStyle: { color: '#b8d7cc', type: 'dashed' } },
      formatter: (params) => `${params[0].axisValue}<br/><b>${params[0].value}</b> 次提问`,
    },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: items.map((item) => item.label),
      axisLine: { lineStyle: { color: '#e4ebe5' } },
      axisTick: { show: false },
      axisLabel: { color: '#81918b', fontSize: 11, margin: 13 },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitNumber: 4,
      axisLabel: { color: '#94a29d', fontSize: 10.5 },
      splitLine: { lineStyle: { color: '#edf1ed', type: 'dashed' } },
    },
    series: [
      {
        name: '提问数',
        type: 'line',
        smooth: 0.38,
        symbol: 'circle',
        symbolSize: 7,
        showSymbol: true,
        data: items.map((item) => item.count),
        lineStyle: { color: '#168b77', width: 3 },
        itemStyle: { color: '#ffffff', borderColor: '#168b77', borderWidth: 2.5 },
        emphasis: { scale: 1.4, itemStyle: { color: '#168b77', borderColor: '#dff3ed', borderWidth: 4 } },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(34, 165, 143, 0.24)' },
            { offset: 1, color: 'rgba(34, 165, 143, 0.015)' },
          ]),
        },
      },
    ],
  }
})

const categoryItems = computed(() => {
  const items = data.value?.category_distribution || []
  const total = items.reduce((sum, item) => sum + item.value, 0)
  return items.map((item, index) => ({
    ...item,
    color: palette[index % palette.length],
    percent: total ? Math.round((item.value / total) * 100) : 0,
  }))
})

const categoryOption = computed(() => ({
  color: categoryItems.value.map((item) => item.color),
  tooltip: {
    trigger: 'item',
    backgroundColor: '#12302d',
    borderWidth: 0,
    padding: [9, 13],
    textStyle: { color: '#f1f8f4', fontSize: 12 },
    formatter: '{b}<br/><b>{c}</b> 篇 · {d}% ', 
  },
  title: {
    text: formatNumber(data.value?.metrics.ready_document_count || 0),
    subtext: '已就绪文档',
    left: 'center',
    top: '35%',
    itemGap: 4,
    textStyle: { color: '#12302d', fontSize: 28, fontWeight: 700, fontFamily: 'Inter, PingFang SC, sans-serif' },
    subtextStyle: { color: '#81918b', fontSize: 11, fontWeight: 400 },
  },
  series: [
    {
      type: 'pie',
      radius: ['61%', '82%'],
      center: ['50%', '45%'],
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 7, borderColor: '#fff', borderWidth: 3 },
      label: { show: false },
      labelLine: { show: false },
      emphasis: { scale: true, scaleSize: 5 },
      data: categoryItems.value.map(({ name, value }) => ({ name, value })),
    },
  ],
}))

const statusRows = computed(() => {
  const status = data.value?.document_status || {}
  return [
    { key: 'ready', label: '已就绪', count: status.ready || 0, color: '#168b77', icon: CheckCircle2 },
    { key: 'processing', label: '处理中', count: status.processing || 0, color: '#e99a4b', icon: Clock3 },
    { key: 'failed', label: '处理失败', count: status.failed || 0, color: '#d86161', icon: ServerCog },
  ]
})

/** 从后端加载工作台数据，失败时保留重试入口。 */
async function loadDashboard() {
  loading.value = true
  errorMessage.value = ''
  try {
    data.value = await dashboardApi.get()
  } catch (error) {
    errorMessage.value = error.message || '统计数据加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(loadDashboard)
</script>

<template>
  <div class="page dashboard">
    <header class="page-header dashboard-head">
      <div>
        <p class="eyebrow">Knowledge Overview</p>
        <h1 class="page-title">{{ greeting }}，{{ authStore.user.value?.display_name }}</h1>
        <p class="page-subtitle">这里是企业知识的最新脉搏，看看知识正在如何被使用。</p>
      </div>
      <div class="head-actions">
        <span class="date-pill"><CalendarDays :size="16" />{{ todayLabel }}</span>
        <RouterLink :to="{ name: 'admin-knowledge', query: { upload: '1' } }" class="btn btn-primary"><Upload :size="17" />上传知识</RouterLink>
      </div>
    </header>

    <div v-if="errorMessage && !data" class="card error-card">
      <span class="error-icon"><ServerCog :size="25" /></span>
      <h2>暂时无法读取统计数据</h2>
      <p>{{ errorMessage }}</p>
      <button class="btn btn-soft" type="button" @click="loadDashboard"><RefreshCw :size="16" />重新加载</button>
    </div>

    <template v-else>
      <section class="metrics-grid" aria-label="核心指标">
        <article v-for="(card, index) in metricCards" :key="card.label" class="card metric-card" :style="{ '--delay': `${index * 55}ms` }">
          <div class="metric-top">
            <span class="metric-label">{{ card.label }}</span>
            <span class="metric-icon" :class="`tone-${card.tone}`"><component :is="card.icon" :size="20" :stroke-width="1.8" /></span>
          </div>
          <div v-if="loading" class="skeleton skeleton-value" />
          <strong v-else class="metric-value">{{ formatNumber(card.value) }}</strong>
          <p class="metric-note"><span class="note-dot" />{{ card.note }}</p>
        </article>
      </section>

      <section class="insight-grid">
        <article class="card chart-card trend-card">
          <div class="card-heading">
            <div><h2>近 7 天提问趋势</h2><p>员工的每一次提问，都是知识被需要的时刻</p></div>
            <div class="trend-total"><span>7 日合计</span><strong>{{ loading ? '—' : trendTotal }}</strong><small>次</small></div>
          </div>
          <div v-if="loading" class="chart-skeleton"><span /></div>
          <BaseChart v-else :option="trendOption" height="275px" />
          <div class="chart-foot">
            <span class="live-dot" />
            <span v-if="peakDay && peakDay.count > 0">本周提问高峰出现在 <b>{{ peakDay.label }}</b>，共 {{ peakDay.count }} 次</span>
            <span v-else>最近 7 天还没有提问记录，分享知识库给团队开始使用吧</span>
          </div>
        </article>

        <article class="card chart-card category-card">
          <div class="card-heading compact">
            <div><h2>知识分类分布</h2><p>已就绪文档的领域构成</p></div>
            <span class="soft-badge">共 {{ data?.metrics?.ready_document_count || 0 }} 篇</span>
          </div>
          <div v-if="loading" class="donut-skeleton"><span /></div>
          <template v-else-if="categoryItems.length">
            <BaseChart :option="categoryOption" height="218px" />
            <div class="category-legend">
              <div v-for="item in categoryItems.slice(0, 4)" :key="item.name" class="legend-row">
                <span class="legend-dot" :style="{ background: item.color }" />
                <span class="legend-name">{{ item.name }}</span>
                <span class="legend-value">{{ item.value }} 篇</span>
                <span class="legend-percent">{{ item.percent }}%</span>
              </div>
            </div>
          </template>
          <div v-else class="mini-empty"><span><FolderOpen :size="25" /></span><strong>还没有就绪的知识</strong><p>上传第一份企业文档，这里会出现分类分布。</p></div>
        </article>
      </section>

      <section class="lower-grid">
        <article class="card recent-card">
          <div class="card-heading compact">
            <div><h2>最近入库</h2><p>最新上传的知识文档与处理进度</p></div>
            <RouterLink :to="{ name: 'admin-knowledge' }" class="text-link">查看全部 <ArrowRight :size="15" /></RouterLink>
          </div>
          <div v-if="loading" class="row-skeletons"><span v-for="n in 3" :key="n" /></div>
          <div v-else-if="data.recent_documents.length" class="document-list">
            <div v-for="doc in data.recent_documents" :key="doc.id" class="document-row">
              <span class="file-badge" :class="`ext-${doc.file_ext}`"><FileText :size="19" /></span>
              <div class="doc-main"><strong :title="doc.title">{{ doc.title }}</strong><span>{{ doc.original_name }} · {{ relativeTime(doc.created_at) }}</span></div>
              <span class="category-pill">{{ doc.category }}</span>
              <span class="status-pill" :class="`status-${doc.status}`"><i />{{ doc.status === 'ready' ? '已就绪' : doc.status === 'failed' ? '失败' : '处理中' }}</span>
              <span class="doc-chunks">{{ doc.status === 'ready' ? `${doc.chunk_count} 个片段` : '—' }}</span>
            </div>
          </div>
          <div v-else class="table-empty"><span><FileText :size="23" /></span><p>还没有文档入库</p><RouterLink :to="{ name: 'admin-knowledge', query: { upload: '1' } }">上传第一份文档</RouterLink></div>
        </article>

        <article class="card engine-card">
          <div class="card-heading compact">
            <div><h2>RAG 引擎</h2><p>当前知识流水线配置</p></div>
            <span class="engine-live"><i />已配置</span>
          </div>
          <div class="pipeline">
            <span>文档</span><i /><span>切分</span><i /><span>嵌入</span><i /><span>检索</span><i /><span>生成</span>
          </div>
          <dl class="engine-list">
            <div><dt><MessageCircle :size="15" />对话模型</dt><dd>{{ data?.system?.llm_model || 'qwen3:8b' }}</dd></div>
            <div><dt><Layers :size="15" />嵌入模型</dt><dd>{{ data?.system?.embedding_model || 'qwen3-embedding:4b' }}</dd></div>
            <div><dt><Database :size="15" />向量数据库</dt><dd>{{ data?.system?.vector_store || 'Chroma' }}</dd></div>
            <div><dt><ServerCog :size="15" />切分与召回</dt><dd>{{ data?.system?.chunk_size || 700 }} 字符 · Top {{ data?.system?.top_k || 4 }}</dd></div>
          </dl>
          <div class="status-summary">
            <div v-for="row in statusRows" :key="row.key" class="status-summary-item">
              <span :style="{ color: row.color }"><component :is="row.icon" :size="15" /></span>
              <small>{{ row.label }}</small><strong>{{ row.count }}</strong>
            </div>
          </div>
        </article>
      </section>
    </template>
  </div>
</template>

<style scoped>
.dashboard { animation: dash-in 360ms ease both; }
@keyframes dash-in { from { opacity: 0; transform: translateY(7px); } to { opacity: 1; transform: none; } }
.dashboard-head { align-items: center; }
.head-actions { display: flex; align-items: center; gap: 12px; }
.date-pill { display: inline-flex; align-items: center; gap: 7px; height: 42px; padding: 0 14px; color: var(--text-soft); border: 1px solid var(--line); border-radius: 12px; background: rgba(255, 255, 255, 0.68); font-size: 12.5px; white-space: nowrap; }
.metrics-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 17px; }
.metric-card { position: relative; padding: 20px 21px 18px; overflow: hidden; animation: card-rise 430ms ease both; animation-delay: var(--delay); }
@keyframes card-rise { from { opacity: 0; transform: translateY(9px); } to { opacity: 1; transform: none; } }
.metric-card::after { position: absolute; right: -28px; bottom: -48px; width: 115px; height: 115px; border: 18px solid rgba(220, 236, 229, 0.25); border-radius: 50%; content: ''; pointer-events: none; }
.metric-top { display: flex; align-items: center; justify-content: space-between; }
.metric-label { color: var(--text-soft); font-size: 13px; font-weight: 600; }
.metric-icon { display: grid; width: 39px; height: 39px; place-items: center; border-radius: 12px; }
.tone-teal { color: #117565; background: #e0f3ed; }
.tone-blue { color: #447b9e; background: #e6f0f7; }
.tone-amber { color: #b7712d; background: #fff0de; }
.tone-rose { color: #bd5557; background: #fbe9e7; }
.metric-value { display: block; margin-top: 16px; color: var(--ink-950); font-family: var(--font-sans); font-size: 34px; font-weight: 720; line-height: 1.1; letter-spacing: -0.035em; font-variant-numeric: tabular-nums; }
.metric-note { display: flex; align-items: center; gap: 6px; margin: 11px 0 0; color: var(--muted); font-size: 11.5px; }
.note-dot { width: 4px; height: 4px; border-radius: 50%; background: #8fbaa9; }
.skeleton { position: relative; overflow: hidden; border-radius: 8px; background: #edf2ed; }
.skeleton::after { position: absolute; inset: 0; background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.72), transparent); content: ''; transform: translateX(-100%); animation: shimmer 1.3s infinite; }
@keyframes shimmer { to { transform: translateX(100%); } }
.skeleton-value { width: 92px; height: 34px; margin-top: 16px; }
.insight-grid { display: grid; grid-template-columns: minmax(0, 1.9fr) minmax(295px, 0.9fr); gap: 17px; margin-top: 17px; }
.chart-card { min-width: 0; padding: 22px 23px 18px; }
.card-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 15px; }
.card-heading h2 { margin: 0; color: var(--ink-950); font-family: var(--font-sans); font-size: 16px; font-weight: 700; line-height: 1.4; }
.card-heading p { margin: 4px 0 0; color: var(--muted); font-size: 11.5px; }
.card-heading.compact { align-items: center; }
.trend-total { display: flex; align-items: baseline; gap: 4px; color: var(--muted); white-space: nowrap; }
.trend-total span { margin-right: 5px; font-size: 10.5px; }
.trend-total strong { color: var(--ink-950); font-size: 23px; line-height: 1; font-weight: 720; font-variant-numeric: tabular-nums; }
.trend-total small { font-size: 10px; }
.chart-card .chart-container { margin-top: 11px; }
.chart-foot { display: flex; align-items: center; gap: 7px; margin-top: 3px; padding-top: 13px; color: var(--muted); border-top: 1px solid #edf1ed; font-size: 11px; }
.chart-foot b { color: var(--brand-700); font-weight: 650; }
.live-dot { width: 6px; height: 6px; flex: 0 0 6px; border-radius: 50%; background: #2fb09a; box-shadow: 0 0 0 3px rgba(47, 176, 154, 0.11); }
.chart-skeleton { display: grid; height: 275px; margin-top: 11px; place-items: center; }
.chart-skeleton span { width: 100%; height: 72%; border-radius: 15px; background: linear-gradient(120deg, #f1f5f1, #e9f1ed, #f4f7f3); background-size: 200% 100%; animation: soft-wave 1.8s ease infinite; }
@keyframes soft-wave { 0%, 100% { background-position: 0 0; } 50% { background-position: 100% 0; } }
.soft-badge { padding: 4px 9px; color: var(--brand-700); border-radius: 8px; background: var(--brand-50); font-size: 10.5px; font-weight: 600; white-space: nowrap; }
.category-card .chart-container { margin-top: 8px; }
.category-legend { display: grid; gap: 7px; margin-top: 5px; }
.legend-row { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 11.5px; }
.legend-dot { width: 7px; height: 7px; flex: 0 0 7px; border-radius: 3px; }
.legend-name { min-width: 0; flex: 1; overflow: hidden; color: var(--text-soft); text-overflow: ellipsis; white-space: nowrap; }
.legend-value { color: var(--ink-900); font-weight: 600; font-variant-numeric: tabular-nums; }
.legend-percent { width: 33px; color: var(--muted); font-size: 10.5px; text-align: right; font-variant-numeric: tabular-nums; }
.donut-skeleton { display: grid; height: 360px; place-items: center; }
.donut-skeleton span { width: 145px; height: 145px; border-radius: 50%; background: conic-gradient(#edf2ee 0 72%, #f6f8f5 72%); animation: soft-wave 1.8s ease infinite; }
.mini-empty { display: flex; min-height: 320px; flex-direction: column; align-items: center; justify-content: center; padding: 20px; text-align: center; }
.mini-empty > span, .table-empty > span { display: grid; width: 52px; height: 52px; place-items: center; color: #7c9c92; border-radius: 16px; background: var(--surface-soft); }
.mini-empty strong { margin-top: 12px; color: var(--ink-900); font-size: 13px; }
.mini-empty p { max-width: 205px; margin: 5px 0 0; color: var(--muted); font-size: 11.5px; }
.lower-grid { display: grid; grid-template-columns: minmax(0, 1.9fr) minmax(295px, 0.9fr); gap: 17px; margin-top: 17px; }
.recent-card, .engine-card { min-width: 0; padding: 22px 23px 18px; }
.text-link { display: inline-flex; align-items: center; gap: 4px; color: var(--brand-700); font-size: 11.5px; font-weight: 600; }
.text-link:hover { color: var(--brand-900, #0b5147); }
.document-list { margin-top: 15px; }
.document-row { display: grid; grid-template-columns: 38px minmax(130px, 1.6fr) minmax(72px, 0.65fr) 74px 70px; align-items: center; gap: 11px; min-height: 60px; padding: 9px 2px; border-top: 1px solid #eef2ee; }
.file-badge { display: grid; width: 36px; height: 36px; place-items: center; color: #117565; border-radius: 10px; background: #e6f4ef; }
.file-badge.ext-pdf { color: #bd5557; background: #fbe9e7; }
.file-badge.ext-txt { color: #9a692b; background: #fff0de; }
.file-badge.ext-docx { color: #2b68a2; background: #edf6fd; }
.file-badge.ext-doc { color: #4c6091; background: #f1f4fb; }
.doc-main { min-width: 0; }
.doc-main strong { display: block; overflow: hidden; color: var(--ink-950); font-size: 12.5px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.doc-main span { display: block; margin-top: 3px; overflow: hidden; color: var(--muted); font-size: 10.5px; text-overflow: ellipsis; white-space: nowrap; }
.category-pill { width: fit-content; max-width: 100%; padding: 3px 8px; overflow: hidden; color: var(--text-soft); border-radius: 7px; background: var(--surface-soft); font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
.status-pill { display: inline-flex; align-items: center; gap: 5px; color: #13715f; font-size: 10.5px; font-weight: 550; white-space: nowrap; }
.status-pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.status-pill.status-failed { color: #c05557; }
.status-pill.status-processing { color: #b67834; }
.doc-chunks { color: var(--muted); font-size: 10.5px; text-align: right; white-space: nowrap; }
.row-skeletons { display: grid; gap: 14px; margin-top: 21px; }
.row-skeletons span { height: 38px; border-radius: 10px; background: linear-gradient(90deg, #f1f4f1, #eaf0ec, #f1f4f1); background-size: 200% 100%; animation: soft-wave 1.5s ease infinite; }
.table-empty { display: flex; min-height: 203px; flex-direction: column; align-items: center; justify-content: center; color: var(--muted); text-align: center; }
.table-empty p { margin: 10px 0 4px; font-size: 12px; }
.table-empty a { color: var(--brand-700); font-size: 11.5px; font-weight: 600; }
.engine-live { display: inline-flex; align-items: center; gap: 5px; color: var(--brand-700); font-size: 10.5px; font-weight: 600; white-space: nowrap; }
.engine-live i { width: 6px; height: 6px; border-radius: 50%; background: #2fb09a; box-shadow: 0 0 0 3px rgba(47, 176, 154, 0.1); }
.pipeline { display: flex; align-items: center; margin: 19px 0 15px; padding: 10px 11px; border-radius: 11px; background: var(--surface-soft); }
.pipeline span { color: var(--text-soft); font-size: 10px; font-weight: 600; white-space: nowrap; }
.pipeline i { height: 1px; flex: 1; margin: 0 5px; background: linear-gradient(90deg, #b8d8cf, #86c8b9); }
.engine-list { margin: 0; }
.engine-list > div { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 1px; border-bottom: 1px solid #eef2ee; }
.engine-list dt { display: flex; align-items: center; gap: 7px; color: var(--muted); font-size: 11px; white-space: nowrap; }
.engine-list dd { margin: 0; overflow: hidden; color: var(--ink-900); font-family: "Cascadia Code", Consolas, monospace; font-size: 10.5px; font-weight: 550; text-align: right; text-overflow: ellipsis; white-space: nowrap; }
.status-summary { display: grid; grid-template-columns: repeat(3, 1fr); gap: 7px; margin-top: 14px; }
.status-summary-item { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; padding: 8px 7px; border: 1px solid #edf1ed; border-radius: 10px; }
.status-summary-item small { flex: 1; color: var(--muted); font-size: 9.5px; white-space: nowrap; }
.status-summary-item strong { width: 100%; padding-left: 21px; color: var(--ink-950); font-size: 15px; line-height: 1.1; font-variant-numeric: tabular-nums; }
.error-card { display: flex; min-height: 330px; flex-direction: column; align-items: center; justify-content: center; padding: 30px; text-align: center; }
.error-icon { display: grid; width: 56px; height: 56px; place-items: center; color: #af5b5c; border-radius: 17px; background: var(--rose-100); }
.error-card h2 { margin: 15px 0 0; font-size: 17px; }
.error-card p { margin: 6px 0 18px; color: var(--muted); font-size: 12.5px; }

@media (max-width: 1180px) {
  .metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .lower-grid { grid-template-columns: 1fr; }
}
@media (max-width: 900px) {
  .dashboard-head { align-items: flex-start; }
  .insight-grid { grid-template-columns: 1fr; }
  .category-card .chart-container { max-width: 300px; margin-right: auto; margin-left: auto; }
  .category-legend { width: 100%; max-width: 340px; margin-right: auto; margin-left: auto; }
  .mini-empty { min-height: 230px; }
  .donut-skeleton { height: 230px; }
}
@media (max-width: 650px) {
  .head-actions { width: 100%; }
  .head-actions .btn { flex: 1; }
  .date-pill { flex: 1; justify-content: center; }
  .metrics-grid { gap: 11px; }
  .metric-card { padding: 16px 14px 14px; border-radius: 17px; }
  .metric-value { font-size: 28px; }
  .metric-note { font-size: 10px; align-items: flex-start; }
  .metric-icon { width: 34px; height: 34px; border-radius: 10px; }
  .chart-card, .recent-card, .engine-card { padding: 19px 16px 16px; border-radius: 18px; }
  .trend-total span { display: none; }
  .document-row { grid-template-columns: 36px minmax(0, 1fr) 65px; gap: 9px; padding: 11px 1px; }
  .document-row .category-pill, .doc-chunks { display: none; }
  .status-pill { justify-self: end; }
}
@media (max-width: 390px) { .metrics-grid { grid-template-columns: 1fr; } }
</style>

