<script setup>
import { computed, onMounted, ref } from 'vue'

const apiBase = import.meta.env.VITE_API_BASE || 'http://localhost:8080'
const token = ref(localStorage.getItem('fruit-admin-token') || '')
const username = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)
const products = ref([])
const settings = ref([])
const summary = ref({})
const integrations = ref({})
const orders = ref([])
const refunds = ref([])
const securityEvents = ref([])
const adCampaigns = ref([])
const players = ref([])
const events = ref([])
const powerupCatalog = ref([])
const powerupLedger = ref([])
const deletionRequests = ref([])
const leaderboard = ref([])
const growthMetrics = ref({})
const redeemCodes = ref([])
const announcements = ref([])
const supportTickets = ref([])
const gameReviews = ref([])
const grantDraft = ref({ player_id: '', item_code: 'hammer', delta: 1 })
const eventDraft = ref(makeEventDraft())
const campaignDraft = ref(makeCampaignDraft())
const redeemDraft = ref(makeRedeemDraft())
const announcementDraft = ref(makeAnnouncementDraft())
const settingLabels = {
  initial_stamina: '新玩家初始体力',
  max_stamina: '体力上限',
  stamina_regen_amount: '每次恢复体力',
  stamina_regen_interval_hours: '恢复间隔（小时）',
  stamina_per_game: '每局消耗体力',
  initial_steps: '每局投放次数',
  revive_limit_per_round: '每局广告复活次数',
  enabled: '启用广告复活',
  reward_steps: '广告奖励体力',
  reward_minutes: '广告奖励时长（分钟）',
  daily_limit: '每日广告次数上限',
  ad_unit_id: '微信激励广告位 ID',
  banner_unit_id: '微信横幅广告位 ID',
  rollout_percent: '灰度开放比例（%）',
  allowlist_player_ids: '体验玩家 ID（逗号分隔）',
  maintenance_message: '未开放时提示',
  score_target: '每日挑战目标分数', reward_item: '挑战奖励道具', reward_quantity: '奖励数量',
  checkin_item: '签到奖励道具', checkin_quantity: '签到奖励数量',
  task_play_item: '完成对局奖励道具', task_play_quantity: '完成对局奖励数量',
  task_score_item: '高分任务奖励道具', task_score_quantity: '高分任务奖励数量',
}
const activeTab = ref('概览')
const signedIn = computed(() => Boolean(token.value))

function localDateTime(date) {
  const offset = date.getTimezoneOffset() * 60000
  return new Date(date.getTime() - offset).toISOString().slice(0, 16)
}

function makeEventDraft() {
  const now = new Date()
  return { id: null, title: '', description: '', starts_at: localDateTime(now), ends_at: localDateTime(new Date(now.getTime() + 7 * 86400000)), reward_item_code: 'hammer', reward_quantity: 1, reward_pool: [], claim_mode: 'once', status: 'active' }
}

function makeCampaignDraft() {
  const now = new Date()
  return { id: null, advertiser_name: '', campaign_name: '', creative_title: '', creative_text: '', image_url: '', target_app_id: '', target_path: '', contracted_amount_yuan: 0, impression_limit: 10000, status: 'draft', starts_at: localDateTime(now), ends_at: localDateTime(new Date(now.getTime() + 7 * 86400000)) }
}

function makeRedeemDraft() {
  const now = new Date()
  return { code: '', title: '', reward_item_code: 'hammer', reward_quantity: 1, max_claims: 100, starts_at: localDateTime(now), ends_at: localDateTime(new Date(now.getTime() + 7 * 86400000)), status: 'active' }
}

function makeAnnouncementDraft() {
  const now = new Date()
  return { title: '', body: '', status: 'active', starts_at: localDateTime(now), ends_at: localDateTime(new Date(now.getTime() + 7 * 86400000)) }
}

async function request(path, options = {}) {
  const response = await fetch(`${apiBase}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(token.value ? { Authorization: `Bearer ${token.value}` } : {}), ...(options.headers || {}) },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.error || `请求失败 (${response.status})`)
  return data
}

async function login() {
  loading.value = true
  error.value = ''
  try {
    const data = await request('/api/admin/login', { method: 'POST', body: JSON.stringify({ username: username.value, password: password.value }) })
    token.value = data.token
    localStorage.setItem('fruit-admin-token', token.value)
    await loadDashboard()
  } catch (e) { error.value = e.message }
  finally { loading.value = false }
}

async function loadDashboard() {
  try {
    const [stats, productRows, settingRows, orderRows, refundRows, securityRows, campaignRows, playerRows, eventRows, publicConfig, ledgerRows, deletionRows, board, growth, codes, notices, tickets, reviews] = await Promise.all([
      request('/api/admin/summary'),
      request('/api/admin/stamina-products'),
      request('/api/admin/settings'),
      request('/api/admin/orders?limit=50'),
      request('/api/admin/refunds'),
      request('/api/admin/security-events?limit=30'),
      request('/api/admin/ad-campaigns'),
      request('/api/admin/players?limit=50'),
      request('/api/admin/events'),
      request('/api/config'),
      request('/api/admin/powerup-ledger'),
      request('/api/admin/deletion-requests'),
      fetch(`${apiBase}/api/leaderboard?period=weekly`).then(response => response.json()),
      request('/api/admin/growth-metrics'),
      request('/api/admin/redeem-codes'),
      request('/api/admin/announcements'),
      request('/api/admin/support-tickets'),
      request('/api/admin/game-reviews'),
    ])
    summary.value = stats
    products.value = productRows
    settings.value = settingRows.filter(row => row.setting_key !== 'birthday_gift_pool').map(row => ({ ...row, draft: { ...structuredClone(row.setting_value), ...(row.setting_key === 'release_controls' ? { allowlist_player_ids: (row.setting_value.allowlist_player_ids || []).join(',') } : {}) } }))
    orders.value = orderRows
    refunds.value = refundRows
    securityEvents.value = securityRows
    adCampaigns.value = campaignRows
    players.value = playerRows
    events.value = eventRows
    powerupCatalog.value = publicConfig.powerups || []
    integrations.value = publicConfig.integrations || {}
    powerupLedger.value = ledgerRows
    deletionRequests.value = deletionRows
    leaderboard.value = board.rows || []
    growthMetrics.value = growth
    redeemCodes.value = codes
    announcements.value = notices
    supportTickets.value = tickets
    gameReviews.value = reviews
  } catch (e) { error.value = e.message; if (e.message.includes('登录')) logout() }
}

async function adjustPowerups(player) {
  const delta = Number(grantDraft.value.delta)
  if (!player?.id || !delta) { error.value = '请先填写玩家 ID 和非零数量'; return }
  try {
    await request(`/api/admin/players/${player.id}/powerups`, { method: 'POST', body: JSON.stringify({ item_code: grantDraft.value.item_code, delta, note: '运营后台调整' }) })
    error.value = ''
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function completeDeletion(row) {
  if (!confirm(`确认注销并清除玩家 ${row.player_id} 的游戏数据？订单金额记录会保留并与账号匿名关联。`)) return
  try { await request(`/api/admin/deletion-requests/${row.id}/complete`, { method: 'POST' }); await loadDashboard() }
  catch (e) { error.value = e.message }
}

async function saveEvent() {
  error.value = ''
  const payload = {
    ...eventDraft.value,
    starts_at: new Date(eventDraft.value.starts_at).toISOString(),
    ends_at: new Date(eventDraft.value.ends_at).toISOString(),
    reward_quantity: Number(eventDraft.value.reward_quantity),
    reward_pool: eventDraft.value.reward_pool || [],
  }
  try {
    const method = eventDraft.value.id ? 'PATCH' : 'POST'
    const path = eventDraft.value.id ? `/api/admin/events/${eventDraft.value.id}` : '/api/admin/events'
    await request(path, { method, body: JSON.stringify(payload) })
    eventDraft.value = makeEventDraft()
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

function editEvent(event) {
  eventDraft.value = {
    ...event,
    reward_pool: event.reward_pool || [],
    starts_at: localDateTime(new Date(event.starts_at)),
    ends_at: localDateTime(new Date(event.ends_at)),
  }
}

function toggleEventReward(code, checked) {
  const current = eventDraft.value.reward_pool || []
  eventDraft.value.reward_pool = checked
    ? [...current.filter(item => item.item_code !== code), { item_code: code, quantity: 1 }]
    : current.filter(item => item.item_code !== code)
}

async function createRedeemCode() {
  try {
    const payload = { ...redeemDraft.value, starts_at: new Date(redeemDraft.value.starts_at).toISOString(), ends_at: new Date(redeemDraft.value.ends_at).toISOString() }
    await request('/api/admin/redeem-codes', { method: 'POST', body: JSON.stringify(payload) })
    redeemDraft.value = makeRedeemDraft()
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function setRedeemStatus(row, status) {
  try { await request(`/api/admin/redeem-codes/${row.id}`, { method: 'PATCH', body: JSON.stringify({ status }) }); await loadDashboard() }
  catch (e) { error.value = e.message }
}

async function createAnnouncement() {
  try {
    const payload = { ...announcementDraft.value, starts_at: new Date(announcementDraft.value.starts_at).toISOString(), ends_at: new Date(announcementDraft.value.ends_at).toISOString() }
    await request('/api/admin/announcements', { method: 'POST', body: JSON.stringify(payload) })
    announcementDraft.value = makeAnnouncementDraft()
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function setAnnouncementStatus(row, status) {
  try { await request(`/api/admin/announcements/${row.id}`, { method: 'PATCH', body: JSON.stringify({ status }) }); await loadDashboard() }
  catch (e) { error.value = e.message }
}

async function setTicketStatus(row, status) {
  try { await request(`/api/admin/support-tickets/${row.id}`, { method: 'PATCH', body: JSON.stringify({ status }) }); await loadDashboard() }
  catch (e) { error.value = e.message }
}

async function viewSupportAttachment(row) {
  const popup = window.open('', '_blank')
  try {
    const response = await fetch(`${apiBase}/api/admin/support-tickets/${row.id}/attachment`, { headers: { Authorization: `Bearer ${token.value}` } })
    if (!response.ok) throw new Error('截图读取失败')
    const url = URL.createObjectURL(await response.blob())
    if (popup) popup.location = url
    else window.open(url, '_blank', 'noopener')
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  } catch (e) { popup?.close(); error.value = e.message }
}

async function resolveGameReview(row, action) {
  if (action === 'rejected' && !confirm('确认将这条成绩排除出排行榜？')) return
  try { await request(`/api/admin/game-reviews/${row.id}`, { method: 'POST', body: JSON.stringify({ action }) }); await loadDashboard() }
  catch (e) { error.value = e.message }
}

function newEvent() { eventDraft.value = makeEventDraft() }

async function saveStaminaProduct(product) {
  error.value = ''
  try {
    await request(`/api/admin/stamina-products/${product.id}`, { method: 'PATCH', body: JSON.stringify({ ...product, price_fen: Math.round(Number(product.price_yuan ?? product.price_fen / 100) * 100) }) })
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function saveSetting(setting) {
  error.value = ''
  try {
    const draft = { ...setting.draft }
    if (setting.setting_key === 'release_controls') draft.allowlist_player_ids = String(draft.allowlist_player_ids || '').split(',').map(value => value.trim()).filter(Boolean)
    await request(`/api/admin/settings/${setting.setting_key}`, { method: 'PUT', body: JSON.stringify(draft) })
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function resolveRefund(row, action) {
  let provider_reference = ''
  if (action === 'complete') {
    provider_reference = prompt('请先在微信商户平台完成退款，再填写退款单号或对账备注：') || ''
    if (!provider_reference.trim()) return
  } else if (!confirm('确认驳回这笔退款申请？')) return
  try {
    await request(`/api/admin/refunds/${row.id}/resolve`, { method: 'POST', body: JSON.stringify({ action, provider_reference }) })
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function saveCampaign() {
  const payload = { ...campaignDraft.value, starts_at: new Date(campaignDraft.value.starts_at).toISOString(), ends_at: new Date(campaignDraft.value.ends_at).toISOString(), contracted_amount_fen: Math.round(Number(campaignDraft.value.contracted_amount_yuan || 0) * 100) }
  try {
    await request('/api/admin/ad-campaigns', { method: 'POST', body: JSON.stringify(payload) })
    campaignDraft.value = makeCampaignDraft()
    await loadDashboard()
  } catch (e) { error.value = e.message }
}

async function setCampaignStatus(campaign, status) {
  try { await request(`/api/admin/ad-campaigns/${campaign.id}`, { method: 'PATCH', body: JSON.stringify({ status }) }); await loadDashboard() }
  catch (e) { error.value = e.message }
}

function logout() {
  token.value = ''
  localStorage.removeItem('fruit-admin-token')
}

function money(fen) { return `¥${(Number(fen || 0) / 100).toFixed(2)}` }

onMounted(() => { if (signedIn.value) loadDashboard() })
</script>

<template>
  <main v-if="!signedIn" class="login-wrap">
    <form class="login-card" @submit.prevent="login">
      <div class="logo">🍊</div><h1>果果碰碰乐</h1><p>运营管理后台</p>
      <label>管理员账号<input v-model.trim="username" autocomplete="username" required></label>
      <label>密码<input v-model="password" type="password" autocomplete="current-password" required></label>
      <p v-if="error" class="error">{{ error }}</p>
      <button :disabled="loading">{{ loading ? '登录中…' : '登录后台' }}</button>
      <small>管理员账号由服务端环境变量初始化</small>
    </form>
  </main>
  <div v-else class="layout">
    <aside class="sidebar"><div class="side-brand">🍊 <b>果果碰碰乐</b></div><p class="side-label">运营管理</p><button v-for="tab in ['概览','排行榜','体力商品','活动送道具','订单','广告投放','玩家','成长运营','广告与规则']" :key="tab" class="nav" :class="{ selected: activeTab === tab }" @click="activeTab = tab">{{ tab }}</button><div class="side-bottom"><span>管理员会话</span><button class="logout" @click="logout">退出登录</button></div></aside>
    <main class="content"><header class="page-head"><div><p class="eyebrow">GAME OPERATIONS</p><h1>{{ activeTab }}</h1></div><button class="refresh" @click="loadDashboard">刷新数据</button></header>
      <p v-if="error" class="error banner">{{ error }}</p>
      <template v-if="activeTab === '概览'"><section class="metrics"><article><span>注册玩家</span><b>{{ summary.total_players || 0 }}</b><small>有效账号</small></article><article><span>今日活跃玩家</span><b>{{ summary.active_players_today || 0 }}</b><small>今日开过局的玩家</small></article><article><span>今日新增</span><b>{{ summary.new_players_today || 0 }}</b><small>新注册账号</small></article><article><span>已支付订单</span><b>{{ summary.paid_orders || 0 }}</b><small>退款完成订单另计</small></article><article><span>累计支付金额</span><b>{{ money(summary.paid_fen) }}</b><small>只统计支付成功订单</small></article><article><span>今日支付金额</span><b>{{ money(summary.paid_fen_today) }}</b><small>{{ summary.paid_orders_today || 0 }} 笔订单</small></article><article><span>今日广告奖励</span><b>{{ summary.ad_rewards_today || 0 }}</b><small>累计 {{ summary.verified_ad_rewards || 0 }} 次</small></article><article><span>今日开局</span><b>{{ summary.sessions_started || 0 }}</b><small>结束 {{ summary.sessions_finished || 0 }} 局</small></article><article><span>今日签到</span><b>{{ summary.checkins_today || 0 }}</b><small>首充人数 {{ summary.first_charge_players || 0 }}</small></article></section><section class="panel notice"><h2>上线配置检查</h2><div class="integration-list"><span :class="integrations.wechat_login ? 'ready' : 'pending'">微信登录 {{ integrations.wechat_login ? '已配置' : '待配置' }}</span><span :class="integrations.wechat_pay ? 'ready' : 'pending'">微信支付 {{ integrations.wechat_pay ? '已配置' : '待配置' }}</span><span :class="integrations.rewarded_ad ? 'ready' : 'pending'">激励广告位 {{ integrations.rewarded_ad ? '已配置' : '待配置' }}</span></div><p>先从小比例灰度和体验玩家名单开始，验证支付到账、广告回调与体力账，再逐步扩大。正式环境需配 HTTPS、最小权限数据库账号和异地备份。</p></section><section class="panel"><div class="panel-head"><div><h2>最近后台安全记录</h2><p>管理员登录成功/失败及后台写操作均会留痕。</p></div></div><div class="table-wrap"><table><thead><tr><th>时间</th><th>类型</th><th>账号</th><th>动作</th><th>来源地址</th></tr></thead><tbody><tr v-for="(row,index) in securityEvents" :key="`${row.event_type}-${index}`"><td>{{ new Date(row.created_at).toLocaleString() }}</td><td>{{ row.event_type === 'login' ? '登录' : '后台操作' }}</td><td>{{ row.actor }}</td><td>{{ row.action }}</td><td>{{ row.remote_addr }}</td></tr><tr v-if="!securityEvents.length"><td colspan="5" class="empty">暂无记录</td></tr></tbody></table></div></section></template>
      <template v-else-if="activeTab === '排行榜'"><section class="panel"><div class="panel-head"><div><h2>本周排行榜</h2><p>按玩家本周最高单局得分排序。</p></div></div><div class="table-wrap"><table><thead><tr><th>名次</th><th>玩家</th><th>最高分</th><th>完成局数</th></tr></thead><tbody><tr v-for="(row,index) in leaderboard" :key="row.id"><td>{{ index + 1 }}</td><td>{{ row.nickname || `玩家 ${row.id}` }}</td><td>{{ row.best_score }}</td><td>{{ row.games }}</td></tr><tr v-if="!leaderboard.length"><td colspan="4" class="empty">还没有已结算的对局</td></tr></tbody></table></div></section></template>
      <template v-else-if="activeTab === '体力商品'"><section class="panel"><div class="panel-head"><div><h2>体力礼包</h2><p>首充礼包每个账号限购一次，固定售价 6 元，并附赠道具。</p></div></div><div class="table-wrap"><table><thead><tr><th>商品编号</th><th>显示名称</th><th>增加体力</th><th>首充赠礼</th><th>价格（元）</th><th>状态</th><th></th></tr></thead><tbody><tr v-for="product in products" :key="product.id"><td><code>{{ product.code }}</code><small v-if="product.is_first_charge" class="table-subtitle">限购一次</small></td><td><input v-model="product.title"></td><td><input v-model.number="product.stamina_amount" type="number" min="1"></td><td>{{ product.bonus_items?.length ? product.bonus_items.map(item => `${item.icon} ×${item.quantity}`).join('  ') : '—' }}</td><td><input v-model.number="product.price_yuan" type="number" min="0.01" step="0.01" :disabled="product.is_first_charge" :placeholder="product.is_first_charge ? '6.00' : (product.price_fen / 100).toFixed(2)"></td><td><select v-model="product.status"><option value="active">上架</option><option value="inactive">下架</option></select></td><td><button class="small-button" @click="saveStaminaProduct(product)">保存</button></td></tr></tbody></table></div></section></template>
      <template v-else-if="activeTab === '订单'"><section class="panel"><div class="panel-head"><div><h2>最近订单</h2><p>支付通知验签后自动到账；重复通知不会重复发放。退款需先在微信商户平台处理，再登记退款单号。</p></div></div><div class="table-wrap"><table><thead><tr><th>订单号</th><th>玩家</th><th>礼包</th><th>体力</th><th>金额</th><th>状态</th><th>退款备注</th><th>创建时间</th></tr></thead><tbody><tr v-for="order in orders" :key="order.order_no"><td><code>{{ order.order_no }}</code></td><td>{{ order.openid }}</td><td>{{ order.product }}</td><td>{{ order.steps }}</td><td>{{ money(order.amount_fen) }}</td><td>{{ order.status }}</td><td>{{ order.refund_status ? `${order.refund_status} · ${order.provider_reference || order.refund_reason}` : '—' }}</td><td>{{ new Date(order.created_at).toLocaleString() }}</td></tr><tr v-if="!orders.length"><td colspan="8" class="empty">还没有订单</td></tr></tbody></table></div></section><section class="panel"><div class="panel-head"><div><h2>退款申请</h2><p>处理前请核对微信商户平台退款结果；完成操作只记录结果，不会代替微信发起退款。</p></div></div><div class="table-wrap"><table><thead><tr><th>订单号</th><th>玩家</th><th>金额</th><th>原因</th><th>申请时间</th><th>操作</th></tr></thead><tbody><tr v-for="row in refunds.filter(item => item.status === 'requested')" :key="row.id"><td><code>{{ row.order_no }}</code></td><td>{{ row.nickname || row.openid }}</td><td>{{ money(row.amount_fen) }}</td><td>{{ row.reason }}</td><td>{{ new Date(row.created_at).toLocaleString() }}</td><td><button class="small-button" @click="resolveRefund(row, 'complete')">登记已退款</button> <button class="small-button" @click="resolveRefund(row, 'reject')">驳回</button></td></tr><tr v-if="!refunds.some(item => item.status === 'requested')"><td colspan="6" class="empty">暂无待处理退款</td></tr></tbody></table></div></section></template>
      <template v-else-if="activeTab === '广告投放'">
        <section class="panel">
          <div class="panel-head"><div><h2>新建赞助广告</h2><p>广告主由运营人员登记，合同金额仅作记录，结算由双方线下完成。</p></div></div>
          <div class="event-form">
            <label>广告主<input v-model.trim="campaignDraft.advertiser_name" placeholder="公司或品牌名称"></label>
            <label>活动名称<input v-model.trim="campaignDraft.campaign_name" placeholder="本次投放活动"></label>
            <label>卡片标题<input v-model.trim="campaignDraft.creative_title" maxlength="120" placeholder="玩家看到的标题"></label>
            <label>卡片说明<input v-model.trim="campaignDraft.creative_text" maxlength="255" placeholder="简短说明"></label>
            <label>图片 HTTPS 地址<input v-model.trim="campaignDraft.image_url" placeholder="可留空"></label>
            <label>目标小程序 AppID<input v-model.trim="campaignDraft.target_app_id" placeholder="跳转目标"></label>
            <label>目标页面路径<input v-model.trim="campaignDraft.target_path" placeholder="例如 pages/index/index"></label>
            <label>合同金额（元）<input v-model.number="campaignDraft.contracted_amount_yuan" type="number" min="0" step="0.01"></label>
            <label>曝光上限（0 为不限）<input v-model.number="campaignDraft.impression_limit" type="number" min="0"></label>
            <label>开始时间<input v-model="campaignDraft.starts_at" type="datetime-local"></label>
            <label>结束时间<input v-model="campaignDraft.ends_at" type="datetime-local"></label>
            <label>状态<select v-model="campaignDraft.status"><option value="draft">草稿</option><option value="active">启用</option></select></label>
            <button class="small-button event-save" @click="saveCampaign">保存广告</button>
          </div>
          <p class="warning">目标小程序 AppID 需要先加入 miniapp/src/manifest.json 的 navigateToMiniProgramAppIdList 并重新提审。图片域名也要加入小程序合法下载域名。</p>
        </section>
        <section class="panel">
          <div class="panel-head"><div><h2>投放记录</h2><p>展示、点击为基础埋点，不是微信广告计费数据。</p></div></div>
          <div class="table-wrap"><table><thead><tr><th>广告主 / 活动</th><th>创意</th><th>合同金额</th><th>曝光</th><th>点击</th><th>时间</th><th>状态</th><th></th></tr></thead>
            <tbody><tr v-for="campaign in adCampaigns" :key="campaign.id">
              <td><b>{{ campaign.advertiser_name }}</b><small class="table-subtitle">{{ campaign.campaign_name }}</small></td>
              <td>{{ campaign.creative_title }}</td><td>{{ money(campaign.contracted_amount_fen) }}</td><td>{{ campaign.impressions }} / {{ campaign.impression_limit || '不限' }}</td><td>{{ campaign.clicks }}<small class="table-subtitle">{{ campaign.impressions ? `${(campaign.clicks / campaign.impressions * 100).toFixed(1)}% CTR` : '0% CTR' }}</small></td>
              <td>{{ new Date(campaign.starts_at).toLocaleDateString() }} 至 {{ new Date(campaign.ends_at).toLocaleDateString() }}</td><td>{{ campaign.status }}</td>
              <td><button v-if="campaign.status === 'active'" class="small-button" @click="setCampaignStatus(campaign, 'paused')">暂停</button><button v-else-if="campaign.status !== 'ended'" class="small-button" @click="setCampaignStatus(campaign, 'active')">启用</button><button v-if="campaign.status !== 'ended'" class="small-button" @click="setCampaignStatus(campaign, 'ended')">结束</button></td>
            </tr><tr v-if="!adCampaigns.length"><td colspan="8" class="empty">还没有广告活动</td></tr></tbody>
          </table></div>
        </section>
      </template>      <template v-else-if="activeTab === '玩家'"><section class="panel"><div class="panel-head"><div><h2>道具库存调整</h2><p>输入玩家 ID 和变化数量；正数补发，负数扣除。每次调整都会记录流水。</p></div></div><div class="event-form"><label>玩家 ID<input v-model.number="grantDraft.player_id" type="number" min="1"></label><label>道具<select v-model="grantDraft.item_code"><option v-for="item in powerupCatalog" :key="item.code" :value="item.code">{{ item.title }}</option></select></label><label>数量变化<input v-model.number="grantDraft.delta" type="number"></label><button class="small-button event-save" @click="adjustPowerups({ id: grantDraft.player_id })">调整库存</button></div></section><section class="panel"><div class="panel-head"><div><h2>最近玩家</h2><p>展示注册、体力余额、今日对局次数和账号状态。</p></div></div><div class="table-wrap"><table><thead><tr><th>ID</th><th>OpenID</th><th>昵称</th><th>体力余额</th><th>今日对局</th><th>状态</th><th>注册时间</th></tr></thead><tbody><tr v-for="player in players" :key="player.id"><td>{{ player.id }}</td><td><code>{{ player.openid }}</code></td><td>{{ player.nickname || '—' }}</td><td>{{ player.stamina_balance }}</td><td>{{ player.plays_today }}</td><td>{{ player.status }}</td><td>{{ new Date(player.created_at).toLocaleString() }}</td></tr><tr v-if="!players.length"><td colspan="7" class="empty">还没有玩家</td></tr></tbody></table></div></section><section class="panel"><div class="panel-head"><div><h2>道具流水</h2><p>最近 100 条领取、消耗和后台调整记录。</p></div></div><div class="table-wrap"><table><thead><tr><th>时间</th><th>玩家</th><th>道具</th><th>变化</th><th>余额</th><th>来源</th></tr></thead><tbody><tr v-for="row in powerupLedger" :key="row.id"><td>{{ new Date(row.created_at).toLocaleString() }}</td><td>{{ row.nickname || row.openid }}</td><td>{{ row.item_title }}</td><td>{{ row.delta > 0 ? '+' : '' }}{{ row.delta }}</td><td>{{ row.balance_after }}</td><td>{{ row.event_type }}</td></tr><tr v-if="!powerupLedger.length"><td colspan="6" class="empty">暂无道具流水</td></tr></tbody></table></div></section><section v-if="deletionRequests.length" class="panel"><h2>账号注销申请</h2><div v-for="row in deletionRequests" :key="row.id" class="deletion-row"><span>玩家 {{ row.player_id }}（{{ row.openid }}） · {{ new Date(row.requested_at).toLocaleString() }}</span><button class="small-button" @click="completeDeletion(row)">确认注销并清除数据</button></div><p class="warning">操作会删除玩家游戏记录、体力流水和道具数据，并匿名化保留订单金额记录。</p></section></template>
      <template v-else-if="activeTab === '活动送道具'"><section class="panel"><div class="panel-head"><div><h2>{{ eventDraft.id ? '编辑活动' : '创建活动' }}</h2><p>可创建节日礼包活动，固定发奖或从你选的奖池中随机发一种。</p></div><button v-if="eventDraft.id" class="refresh" @click="newEvent">新建活动</button></div><div class="event-form"><label>活动名称<input v-model="eventDraft.title" maxlength="100" placeholder="例如：春节快乐礼包"></label><label>活动说明<input v-model="eventDraft.description" maxlength="255" placeholder="简短告诉玩家活动内容"></label><label>奖励道具<select v-model="eventDraft.reward_item_code"><option v-for="item in powerupCatalog" :key="item.code" :value="item.code">{{ item.icon }} {{ item.title }}</option></select></label><label>奖励数量<input v-model.number="eventDraft.reward_quantity" type="number" min="1"></label><fieldset class="reward-pool"><legend>随机奖池（可选，多选后每人随机获得一种）</legend><label v-for="item in powerupCatalog" :key="item.code"><input type="checkbox" :checked="eventDraft.reward_pool?.some(reward => reward.item_code === item.code)" @change="toggleEventReward(item.code, $event.target.checked)">{{ item.icon }} {{ item.title }} ×1</label></fieldset><label>领取方式<select v-model="eventDraft.claim_mode"><option value="once">每位玩家一次</option><option value="daily">每天一次</option></select></label><label>活动状态<select v-model="eventDraft.status"><option value="active">启用</option><option value="inactive">暂停</option></select></label><label>开始时间<input v-model="eventDraft.starts_at" type="datetime-local"></label><label>结束时间<input v-model="eventDraft.ends_at" type="datetime-local"></label><button class="small-button event-save" @click="saveEvent">{{ eventDraft.id ? '保存活动' : '创建活动' }}</button></div></section><section class="panel"><div class="panel-head"><div><h2>活动列表</h2><p>已领取次数会累计显示。</p></div></div><div class="table-wrap"><table><thead><tr><th>活动</th><th>奖励</th><th>领取规则</th><th>活动时间</th><th>已领取</th><th>状态</th><th></th></tr></thead><tbody><tr v-for="event in events" :key="event.id"><td><b>{{ event.title }}</b><small class="table-subtitle">{{ event.description }}</small></td><td>{{ event.reward_pool?.length ? `随机 ${event.reward_pool.length} 种` : `${event.reward_title} × ${event.reward_quantity}` }}</td><td>{{ event.claim_mode === 'daily' ? '每天一次' : '每人一次' }}</td><td>{{ new Date(event.starts_at).toLocaleDateString() }} 至 {{ new Date(event.ends_at).toLocaleDateString() }}</td><td>{{ event.claim_count }}</td><td>{{ event.status === 'active' ? '启用' : '暂停' }}</td><td><button class="small-button" @click="editEvent(event)">编辑</button></td></tr><tr v-if="!events.length"><td colspan="7" class="empty">暂无活动</td></tr></tbody></table></div></section></template>
      <template v-else-if="activeTab === '成长运营'"><section class="metrics growth-metrics"><article><span>付费转化率</span><b>{{ growthMetrics.payer_conversion_percent || 0 }}%</b><small>{{ growthMetrics.payers || 0 }} 位付费玩家</small></article><article><span>次日留存</span><b>{{ growthMetrics.d1_retention_percent || 0 }}%</b><small>{{ growthMetrics.d1_returned_players || 0 }} / {{ growthMetrics.d1_cohort_players || 0 }} 人</small></article><article><span>待复核成绩</span><b>{{ growthMetrics.flagged_today || 0 }}</b><small>今日标记</small></article><article><span>未处理反馈</span><b>{{ growthMetrics.unresolved_tickets || 0 }}</b><small>待处理工单</small></article><article><span>今日兑换</span><b>{{ growthMetrics.redeem_claims_today || 0 }}</b><small>挑战礼包 {{ growthMetrics.challenge_claims_today || 0 }}</small></article></section><section class="panel"><div class="panel-head"><div><h2>创建礼包兑换码</h2><p>每个玩家每个兑换码限领一次；0 表示不限制总领取人数。</p></div></div><div class="event-form"><label>兑换码<input v-model.trim="redeemDraft.code" maxlength="32" placeholder="例如 FRUIT2026"></label><label>礼包名称<input v-model.trim="redeemDraft.title" maxlength="100" placeholder="节日礼包"></label><label>奖励道具<select v-model="redeemDraft.reward_item_code"><option v-for="item in powerupCatalog" :key="item.code" :value="item.code">{{ item.icon }} {{ item.title }}</option></select></label><label>奖励数量<input v-model.number="redeemDraft.reward_quantity" type="number" min="1" max="100"></label><label>总领取上限<input v-model.number="redeemDraft.max_claims" type="number" min="0"></label><label>开始时间<input v-model="redeemDraft.starts_at" type="datetime-local"></label><label>结束时间<input v-model="redeemDraft.ends_at" type="datetime-local"></label><button class="small-button event-save" @click="createRedeemCode">创建兑换码</button></div><div class="table-wrap"><table><thead><tr><th>兑换码</th><th>礼包</th><th>领取</th><th>有效期</th><th>状态</th><th></th></tr></thead><tbody><tr v-for="row in redeemCodes" :key="row.id"><td><code>{{ row.code }}</code></td><td>{{ row.title }} · {{ row.reward_title }} ×{{ row.reward_quantity }}</td><td>{{ row.claim_count }} / {{ row.max_claims || '不限' }}</td><td>{{ new Date(row.ends_at).toLocaleDateString() }}</td><td>{{ row.status }}</td><td><button class="small-button" @click="setRedeemStatus(row,row.status === 'active' ? 'inactive' : 'active')">{{ row.status === 'active' ? '停用' : '启用' }}</button></td></tr><tr v-if="!redeemCodes.length"><td colspan="6" class="empty">还没有兑换码</td></tr></tbody></table></div></section><section class="panel"><div class="panel-head"><div><h2>游戏公告</h2><p>公告在小程序成长页展示。</p></div></div><div class="event-form"><label>标题<input v-model.trim="announcementDraft.title" maxlength="120"></label><label>正文<textarea v-model.trim="announcementDraft.body" maxlength="10000"></textarea></label><label>开始时间<input v-model="announcementDraft.starts_at" type="datetime-local"></label><label>结束时间<input v-model="announcementDraft.ends_at" type="datetime-local"></label><button class="small-button event-save" @click="createAnnouncement">发布公告</button></div><div class="deletion-row" v-for="notice in announcements" :key="notice.id"><span><b>{{ notice.title }}</b> · {{ new Date(notice.starts_at).toLocaleDateString() }} 至 {{ new Date(notice.ends_at).toLocaleDateString() }}</span><button class="small-button" @click="setAnnouncementStatus(notice,notice.status === 'active' ? 'inactive' : 'active')">{{ notice.status === 'active' ? '停用' : '启用' }}</button></div></section><section class="panel"><div class="panel-head"><div><h2>玩家反馈</h2><p>截图由登录管理员接口读取，不提供公开文件地址。</p></div></div><div class="table-wrap"><table><thead><tr><th>时间</th><th>玩家</th><th>问题描述</th><th>截图</th><th>状态</th><th></th></tr></thead><tbody><tr v-for="row in supportTickets" :key="row.id"><td>{{ new Date(row.created_at).toLocaleString() }}</td><td>{{ row.nickname || `玩家 ${row.player_id}` }}</td><td>{{ row.message }}</td><td><button v-if="row.attachment_path" class="small-button" @click="viewSupportAttachment(row)">查看</button><span v-else>—</span></td><td>{{ row.status }}</td><td><button class="small-button" @click="setTicketStatus(row,row.status === 'open' ? 'in_progress' : row.status === 'in_progress' ? 'resolved' : 'open')">{{ row.status === 'open' ? '开始处理' : row.status === 'in_progress' ? '标记完成' : '重新打开' }}</button></td></tr><tr v-if="!supportTickets.length"><td colspan="6" class="empty">暂无反馈</td></tr></tbody></table></div></section><section class="panel"><div class="panel-head"><div><h2>异常成绩复核</h2><p>接近服务端分数阈值的成绩不会进入排行榜，管理员确认后可恢复。</p></div></div><div class="table-wrap"><table><thead><tr><th>结束时间</th><th>玩家</th><th>分数</th><th>投放次数</th><th>最高水果等级</th><th>标记原因</th><th></th></tr></thead><tbody><tr v-for="row in gameReviews" :key="row.id"><td>{{ new Date(row.ended_at).toLocaleString() }}</td><td>{{ row.nickname || `玩家 ${row.player_id}` }}</td><td>{{ row.score }}</td><td>{{ row.steps_used }}</td><td>{{ row.max_fruit_level + 1 }}</td><td>{{ row.review_reason }}</td><td><button class="small-button" @click="resolveGameReview(row,'approved')">通过</button> <button class="small-button" @click="resolveGameReview(row,'rejected')">排除</button></td></tr><tr v-if="!gameReviews.length"><td colspan="7" class="empty">没有待复核成绩</td></tr></tbody></table></div></section></template>
      <template v-else><section class="panel" v-for="setting in settings" :key="setting.setting_key"><div class="panel-head"><div><h2>{{ setting.setting_key === 'ad_revive' ? '激励广告复活' : setting.setting_key === 'ad_stamina_pass' ? '广告换无限体力' : setting.setting_key === 'retention_rewards' ? '签到与任务奖励' : setting.setting_key === 'release_controls' ? '灰度发布与维护开关' : setting.setting_key === 'daily_challenge' ? '每日挑战' : '体力与游戏规则' }}</h2><p>{{ setting.setting_key === 'ad_revive' ? '奖励步数、广告位 ID 与每日次数限制' : setting.setting_key === 'ad_stamina_pass' ? '看广告换限时免体力消耗；每天最多 3 次，时长最多叠加 3 小时' : setting.setting_key === 'retention_rewards' ? '签到和每日任务奖励道具及数量' : setting.setting_key === 'release_controls' ? '先用体验玩家名单和开放比例小范围试运营' : setting.setting_key === 'daily_challenge' ? '每日最高分目标及挑战礼包' : '体力上限、恢复速度与每局消耗' }}</p></div><button class="small-button" @click="saveSetting(setting)">保存</button></div><div class="settings-grid"><label v-for="(value, key) in setting.draft" :key="key" class="setting-field"><span>{{ settingLabels[key] || key }}</span><input v-if="typeof value === 'number'" v-model.number="setting.draft[key]" type="number" min="0" :max="key === 'rollout_percent' ? 100 : undefined"><select v-else-if="typeof value === 'boolean'" v-model="setting.draft[key]"><option :value="true">开启</option><option :value="false">关闭</option></select><select v-else-if="key.endsWith('_item')" v-model="setting.draft[key]"><option v-for="item in powerupCatalog" :key="item.code" :value="item.code">{{ item.title }}</option></select><textarea v-else-if="key === 'allowlist_player_ids'" v-model="setting.draft[key]" placeholder="例如：12,38,105" /><input v-else v-model="setting.draft[key]"></label></div><p v-if="setting.setting_key === 'ad_revive' || setting.setting_key === 'ad_stamina_pass'" class="warning">激励广告需填写微信广告位 ID 并在小程序后台启用；奖励上限由服务端控制。</p><p v-if="setting.setting_key === 'release_controls'" class="warning">开启维护/灰度限制后，不在名单且未命中开放比例的玩家无法开局。名单使用玩家 ID，百分比按玩家固定分桶。</p></section></template>
    </main>
  </div>
</template>
