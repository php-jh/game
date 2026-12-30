<script setup>
import { computed, getCurrentInstance, onUnmounted, ref } from 'vue'
import { onHide, onReady, onShow, onShareAppMessage } from '@dcloudio/uni-app'
import { API_BASE } from '../../config.js'

const score = ref(0)
const maxFruitLevel = ref(0)
const steps = ref(25)
const current = ref(0)
const next = ref(0)
const gameOver = ref(false)
const gameStarted = ref(false)
const showTutorial = ref(!uni.getStorageSync('fruit-bump-mini-tutorial-seen'))
const practiceUsed = ref(uni.getStorageSync('fruit-bump-mini-practice-used') === 'yes')
const practiceRound = ref(false)
const blockedReason = ref('')
const paused = ref(false)
const catalog = ref([])
const bannerAdUnitId = ref('')
const rewardedAdUnitId = ref('')
const adStaminaPass = ref({ enabled: false, reward_minutes: 60, daily_limit: 3, ad_unit_id: '' })
const rewardedSteps = ref(0)
const storeOpen = ref(false)
const activityOpen = ref(false)
const events = ref([])
const retentionOpen = ref(false)
const leaderboardOpen = ref(false)
const retention = ref({ checked_in: false, streak: 0, checkin_reward: {}, tasks: [] })
const birthdayMonthDay = ref('')
const birthdayInfo = ref({ is_birthday: false, claimed: false, reward_available: false, package_count: 0 })
const birthdayPickerValue = ref('2000-01-01')
const growthOpen = ref(false)
const achievements = ref([])
const fruitAlbum = ref([])
const dailyChallenge = ref({ progress: 0, target: 1000, complete: false, claimed: false, reward_icon: '🎁', reward_title: '道具', reward_quantity: 1 })
const redeemCodeInput = ref('')
const announcements = ref([])
const supportMessage = ref('')
const supportScreenshot = ref('')
const supportSending = ref(false)
const leaderboard = ref([])
const friendsOpen = ref(false)
const friendCodeInput = ref('')
const friendRows = ref([])
const friendLeaderboard = ref({ friend_code: '', today: [], yesterday_winner: null, yesterday_is_me: false, yesterday_reward_claimed: false, reward_items: [] })
const unclaimedEvents = computed(() => events.value.filter(event => !event.claimed).length)
const stamina = ref(100)
const firstChargeClaimed = ref(false)
const currentOrderNo = ref('')
const currentOrderStatus = ref('')
const sponsoredAd = ref(null)
const staminaUnlimitedUntil = ref('')
const staminaBoostMinutesLeft = ref(0)
const adPassesToday = ref(0)
const watchingStaminaPassAd = ref(false)
const visibleCatalog = computed(() => catalog.value.filter(product => !product.is_first_charge || !firstChargeClaimed.value))
const staminaMax = ref(100)
const staminaCost = ref(10)
const regularStaminaCost = ref(10)
const staminaRegen = ref(10)
const regenIntervalHours = ref(1)
const powerupDefinitions = [
  { id: 'hammer', name: '锤子', emoji: '🔨', hint: '敲掉一个水果', starting: 3 },
  { id: 'bomb', name: '炸弹', emoji: '💣', hint: '清除附近水果', starting: 2 },
  { id: 'freeze', name: '冰冻', emoji: '❄️', hint: '冻结 5 秒', starting: 2 },
]
function loadPowerups() {
  const saved = uni.getStorageSync('fruit-bump-powerups') || {}
  return Object.fromEntries(powerupDefinitions.map(item => [item.id, Math.max(0, Number(saved[item.id] ?? item.starting))]))
}
const powerupCounts = ref(loadPowerups())
const selectedPowerup = ref('')
const powerupMessage = ref('')
const freezeLeft = ref(0)
const difficulty = ref('normal')
const difficultySettings = {
  easy: { gravity: 0.17, dangerRatio: 0.19 },
  normal: { gravity: 0.23, dangerRatio: 0.25 },
  hard: { gravity: 0.31, dangerRatio: 0.31 },
}
const fruits = [
  { emoji: '🍒', radius: 15, color: '#e96158', points: 2 },
  { emoji: '🍓', radius: 19, color: '#ef5360', points: 4 },
  { emoji: '🍇', radius: 23, color: '#985cbb', points: 7 },
  { emoji: '🍊', radius: 27, color: '#f3a342', points: 10 },
  { emoji: '🍎', radius: 32, color: '#e94f44', points: 15 },
  { emoji: '🍐', radius: 37, color: '#8dbb54', points: 22 },
  { emoji: '🍑', radius: 43, color: '#f27d69', points: 30 },
  { emoji: '🍍', radius: 49, color: '#eab849', points: 42 },
  { emoji: '🥥', radius: 56, color: '#a87955', points: 58 },
  { emoji: '🍉', radius: 64, color: '#54aa62', points: 80 },
]
let canvasNode
let ctx
let width = 0
let height = 0
let canvasLeft = 0
let canvasTop = 0
let aimX = 180
let items = []
let raf = 0
let previous = 0
const instance = getCurrentInstance()
let sessionNo = ''
let sessionFinished = true
let canvasReady = false
let pendingStart = false
let pendingResume = false
let pendingPracticeStart = false
let powerupMessageTimer
let lastRoundSaveAt = 0
let staminaPassTimer
const activeRoundStorageKey = 'fruit-bump-mini-active-round-v1'

onShareAppMessage(() => ({
  title: gameOver.value ? `我在果果碰碰乐得了 ${score.value} 分，来挑战我！` : '来玩果果碰碰乐，看看你能合成多大的水果！',
  path: '/pages/index/index',
}))

function randomFruit() {
  if (difficulty.value === 'easy') return Math.random() < 0.82 ? Math.floor(Math.random() * 3) : 3 + Math.floor(Math.random() * 2)
  if (difficulty.value === 'hard') return Math.random() < 0.45 ? Math.floor(Math.random() * 4) : 2 + Math.floor(Math.random() * 5)
  return Math.random() < 0.72 ? Math.floor(Math.random() * 5) : Math.floor(Math.random() * 7)
}
function setDifficulty(level) { if (difficulty.value !== level) difficulty.value = level }
function resetQueue() { current.value = randomFruit(); next.value = randomFruit() }
function addFruit(x, y, level, vx = 0, vy = 0) { items.push({ x, y, vx, vy, level, radius: fruits[level].radius }) }
function savePowerups() { uni.setStorageSync('fruit-bump-powerups', powerupCounts.value) }
function choosePowerup(id) {
  if (!gameStarted.value || gameOver.value || paused.value || powerupCounts.value[id] <= 0) return
  if (id === 'freeze') {
    consumePowerup('freeze', () => {
      freezeLeft.value = 5000
      selectedPowerup.value = ''
      powerupMessage.value = '冰冻生效 5 秒'
    })
    return
  }
  selectedPowerup.value = selectedPowerup.value === id ? '' : id
  powerupMessage.value = selectedPowerup.value ? `点选要${id === 'hammer' ? '敲掉' : '炸开'}的位置` : ''
}
function refillPowerupsDemo() {
  for (const item of powerupDefinitions) powerupCounts.value[item.id] += item.starting
  savePowerups()
  powerupMessage.value = '试玩库存已补充'
  clearTimeout(powerupMessageTimer)
  powerupMessageTimer = setTimeout(() => { powerupMessage.value = '' }, 1500)
}
function usePowerupAt(event) {
  const touch = event.changedTouches?.[0] || event.touches?.[0]
  const x = (touch?.clientX ?? touch?.pageX ?? touch?.x ?? aimX + canvasLeft) - canvasLeft
  const y = (touch?.clientY ?? touch?.pageY ?? touch?.y ?? 42 + canvasTop) - canvasTop
  let changed = false
  let targets = []
  if (selectedPowerup.value === 'hammer') {
    let closest = -1, nearestDistance = 74
    items.forEach((item, index) => { const distance = Math.hypot(item.x - x, item.y - y); if (distance < nearestDistance) { closest = index; nearestDistance = distance } })
    if (closest >= 0) { targets = [closest]; changed = true }
  } else if (selectedPowerup.value === 'bomb') {
    targets = items.map((item, index) => Math.hypot(item.x - x, item.y - y) <= 92 ? index : -1).filter(index => index >= 0)
    changed = targets.length > 0
  }
  if (changed) {
    const kind = selectedPowerup.value
    consumePowerup(kind, () => {
      const targetSet = new Set(targets)
      items = items.filter((_item, index) => !targetSet.has(index))
      powerupMessage.value = kind === 'hammer' ? '敲掉了一个水果' : '炸弹清出了空间'
    })
  } else powerupMessage.value = '这里没有可以清除的水果'
  selectedPowerup.value = ''
  clearTimeout(powerupMessageTimer)
  powerupMessageTimer = setTimeout(() => { powerupMessage.value = '' }, 1500)
}

function sizeCanvas() {
  uni.createSelectorQuery().in(instance.proxy).select('#game-canvas').fields({ node: true, size: true, rect: true }).exec(result => {
    const info = result && result[0]
    if (!info || !info.node) return
    canvasNode = info.node
    ctx = canvasNode.getContext('2d')
    const dpr = uni.getSystemInfoSync().pixelRatio || 1
    width = info.width
    height = info.height
    canvasLeft = info.left || 0
    canvasTop = info.top || 0
    canvasNode.width = width * dpr
    canvasNode.height = height * dpr
    ctx.scale(dpr, dpr)
    aimX = width / 2
    canvasReady = true
    draw()
    if (pendingResume) { pendingResume = false; resumeExistingGame() }
    else if (pendingPracticeStart) { pendingPracticeStart = false; startFreePractice() }
    else if (pendingStart) { pendingStart = false; resetGame() }
  })
}

function startBoard() {
  items = []
  score.value = 0
  maxFruitLevel.value = 0
  steps.value = 25
  rewardedSteps.value = 0
  gameOver.value = false
  gameStarted.value = true
  blockedReason.value = ''
  paused.value = false
  selectedPowerup.value = ''
  freezeLeft.value = 0
  resetQueue()
  previous = 0
  saveActiveRound(true)
  if (canvasNode) raf = canvasNode.requestAnimationFrame(frame)
}

function resetGame() {
  if (gameStarted.value && !gameOver.value) return
  if (!canvasReady) { pendingStart = true; return }
  if (API_BASE.includes('example.com')) { sessionNo = ''; sessionFinished = true; practiceRound.value = false; startBoard(); return }
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) { uni.showToast({ title: '微信登录中，请稍后', icon: 'none' }); return }
  uni.request({
    url: `${API_BASE}/api/game/start`,
    method: 'POST',
    header: { Authorization: `Bearer ${token}` },
    success: result => {
      if (result.statusCode === 200) {
        sessionNo = result.data.session_no
        sessionFinished = false
        stamina.value = result.data.stamina
        staminaMax.value = result.data.stamina_max
        regularStaminaCost.value = result.data.regular_stamina_cost || result.data.stamina_cost
        staminaCost.value = result.data.stamina_cost
        staminaRegen.value = result.data.regen_amount
        regenIntervalHours.value = result.data.regen_interval_hours
        practiceRound.value = false
        startBoard()
      } else if (result.statusCode === 402) {
        stamina.value = result.data.stamina
        staminaMax.value = result.data.stamina_max
        blockedReason.value = '体力不足'
        gameOver.value = true
        storeOpen.value = true
      } else {
        uni.showToast({ title: result.data?.error || '暂时无法开始游戏', icon: 'none' })
      }
    },
    fail: () => uni.showToast({ title: '无法连接游戏服务', icon: 'none' }),
  })
}

function startFreePractice() {
  if (practiceUsed.value || (gameStarted.value && !gameOver.value)) return
  if (!canvasReady) { pendingPracticeStart = true; return }
  practiceUsed.value = true
  uni.setStorageSync('fruit-bump-mini-practice-used', 'yes')
  practiceRound.value = true
  sessionNo = ''
  sessionFinished = true
  startBoard()
}

function returnToLobby() {
  if (canvasNode && raf) canvasNode.cancelAnimationFrame(raf)
  uni.removeStorageSync(activeRoundStorageKey)
  sessionNo = ''
  sessionFinished = true
  gameStarted.value = false
  gameOver.value = false
  blockedReason.value = ''
  paused.value = false
  items = []
  draw()
}

function resumeExistingGame() {
  if (API_BASE.includes('example.com')) return
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return
  if (!canvasReady) { pendingResume = true; return }
  uni.request({ url: `${API_BASE}/api/game/active`, header: { Authorization: `Bearer ${token}` }, success: result => {
    let saved = null
    try { saved = uni.getStorageSync(activeRoundStorageKey) || null } catch {}
    if (result.statusCode !== 200) return
    if (!result.data.active) {
      if (saved?.practiceRound) {
        restoreSavedRound(saved, '', true)
        uni.showToast({ title: '已恢复免费练习', icon: 'none' })
      } else uni.removeStorageSync(activeRoundStorageKey)
      return
    }
    const activeSession = result.data.active.session_no
    const restored = Boolean(saved && saved.sessionNo === activeSession && Array.isArray(saved.items))
    if (restored) {
      restoreSavedRound(saved, activeSession, false)
      uni.showToast({ title: '已恢复上一局，没有再次扣体力', icon: 'none' })
    }
    if (!restored) {
      sessionNo = activeSession
      sessionFinished = false
      practiceRound.value = false
      startBoard()
      uni.showToast({ title: '已恢复本局，不会再次扣体力', icon: 'none' })
    }
  } })
}

function restoreSavedRound(saved, activeSession, isPractice) {
  sessionNo = activeSession
  sessionFinished = isPractice
  score.value = Number(saved.score) || 0
  maxFruitLevel.value = Number(saved.maxFruitLevel) || 0
  steps.value = Number(saved.steps) || 0
  current.value = Number(saved.current) || 0
  next.value = Number(saved.next) || 0
  difficulty.value = saved.difficulty || 'normal'
  paused.value = Boolean(saved.paused)
  freezeLeft.value = Number(saved.freezeLeft) || 0
  rewardedSteps.value = Number(saved.rewardedSteps) || 0
  aimX = Number(saved.aimX) || width / 2
  practiceRound.value = isPractice
  items = saved.items
  gameStarted.value = true
  gameOver.value = false
  previous = 0
  lastRoundSaveAt = Date.now()
  raf = canvasNode.requestAnimationFrame(frame)
}

function saveActiveRound(force = false) {
  if (gameOver.value) { uni.removeStorageSync(activeRoundStorageKey); return }
  if (!gameStarted.value || sessionFinished && !practiceRound.value) return
  const now = Date.now()
  if (!force && now - lastRoundSaveAt < 1000) return
  const snapshot = { sessionNo, score: score.value, maxFruitLevel: maxFruitLevel.value, steps: steps.value, current: current.value, next: next.value, difficulty: difficulty.value, paused: paused.value, freezeLeft: freezeLeft.value, rewardedSteps: rewardedSteps.value, aimX, practiceRound: practiceRound.value, items }
  try { uni.setStorageSync(activeRoundStorageKey, snapshot); lastRoundSaveAt = now } catch {}
}

function dismissTutorial() {
  showTutorial.value = false
  uni.setStorageSync('fruit-bump-mini-tutorial-seen', 'yes')
}

function handleTouch(event) {
  const touch = event.touches?.[0] || event.changedTouches?.[0]
  if (touch) {
    const rawX = touch.clientX ?? touch.pageX ?? touch.x ?? width / 2 + canvasLeft
    aimX = Math.max(15, Math.min(width - 15, rawX - canvasLeft))
  }
}

function drop(event) {
  if (!gameStarted.value || gameOver.value || paused.value || steps.value <= 0) return
  if (selectedPowerup.value) { usePowerupAt(event || {}); return }
  const f = fruits[current.value]
  const x = Math.max(f.radius + 8, Math.min(width - f.radius - 8, aimX))
  if (items.some(item => Math.abs(item.x - x) < item.radius + f.radius - 3 && item.y < 70 && item.y > 25)) return
  addFruit(x, 42, current.value)
  steps.value -= 1
  current.value = next.value
  next.value = randomFruit()
  if (steps.value === 0) gameOver.value = true
  saveActiveRound(true)
}

function update(delta) {
  if (freezeLeft.value > 0) { freezeLeft.value = Math.max(0, freezeLeft.value - delta); return }
  const factor = Math.min(delta / 16.67, 2)
  for (const item of items) {
    item.vy += difficultySettings[difficulty.value].gravity * factor
    item.x += item.vx * factor
    item.y += item.vy * factor
    if (item.x < item.radius + 8) { item.x = item.radius + 8; item.vx = Math.abs(item.vx) * 0.3 }
    if (item.x > width - item.radius - 8) { item.x = width - item.radius - 8; item.vx = -Math.abs(item.vx) * 0.3 }
    if (item.y > height - item.radius - 8) { item.y = height - item.radius - 8; item.vy *= -0.18; if (Math.abs(item.vy) < 0.8) item.vy = 0 }
  }
  for (let pass = 0; pass < 3; pass++) {
    for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
      const a = items[i], b = items[j], dx = b.x - a.x, dy = b.y - a.y, dist = Math.hypot(dx, dy) || 0.01, min = a.radius + b.radius
      if (dist >= min) continue
      if (a.level === b.level && a.level < fruits.length - 1) {
        const level = a.level + 1
        maxFruitLevel.value = Math.max(maxFruitLevel.value, level)
        addFruit((a.x + b.x) / 2, (a.y + b.y) / 2, level, 0, -1.4)
        a.dead = true; b.dead = true
        score.value += fruits[level].points
        break
      }
      const nx = dx / dist, ny = dy / dist, push = (min - dist) / 2
      a.x -= nx * push * 0.52; a.y -= ny * push * 0.52; b.x += nx * push * 0.52; b.y += ny * push * 0.52
    }
  }
  items = items.filter(item => !item.dead)
  const line = height * difficultySettings[difficulty.value].dangerRatio
  if (items.some(item => item.y - item.radius < line && item.y > line + 20 && Math.abs(item.vy) < 1)) gameOver.value = true
}

function draw() {
  if (!ctx) return
  ctx.clearRect(0, 0, width, height)
  ctx.fillStyle = '#fff6df'; ctx.fillRect(0, 0, width, height)
  ctx.strokeStyle = 'rgba(184, 139, 82, 0.15)'; ctx.lineWidth = 1; ctx.beginPath()
  for (let x = 16; x < width; x += 32) { ctx.moveTo(x, 12); ctx.lineTo(x, height - 12) }
  for (let y = 16; y < height; y += 32) { ctx.moveTo(12, y); ctx.lineTo(width - 12, y) }
  ctx.stroke()
  const dangerY = height * difficultySettings[difficulty.value].dangerRatio
  ctx.setLineDash([5, 5]); ctx.strokeStyle = '#d58c70'; ctx.beginPath(); ctx.moveTo(8, dangerY); ctx.lineTo(width - 8, dangerY); ctx.stroke(); ctx.setLineDash([])
  if (!gameOver.value) drawFruit(aimX, 42, fruits[current.value], 0.75)
  for (const item of items) drawFruit(item.x, item.y, fruits[item.level], 1)
}

function drawFruit(x, y, fruit, alpha) {
  ctx.save(); ctx.globalAlpha = alpha
  ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(x, y, fruit.radius, 0, Math.PI * 2); ctx.fill()
  ctx.font = `${fruit.radius * 1.45}px sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(fruit.emoji, x, y)
  ctx.restore()
}

function frame(time) {
  if (!paused.value && !gameOver.value) update(previous ? time - previous : 16.67)
  previous = time
  draw()
  if (gameOver.value && !sessionFinished) finishSession()
  else if (gameOver.value) uni.removeStorageSync(activeRoundStorageKey)
  if (!gameOver.value) { saveActiveRound(); raf = canvasNode.requestAnimationFrame(frame) }
}

function fetchCatalog() {
  uni.request({ url: `${API_BASE}/api/config`, success: result => { if (result.statusCode === 200) { catalog.value = result.data.stamina_products || []; bannerAdUnitId.value = result.data.settings?.ad_revive?.banner_unit_id || ''; rewardedAdUnitId.value = result.data.settings?.ad_revive?.ad_unit_id || ''; adStaminaPass.value = result.data.settings?.ad_stamina_pass || adStaminaPass.value } } })
}

function loadPlayerPowerups() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token || API_BASE.includes('example.com')) return
  uni.request({
    url: `${API_BASE}/api/player/powerups`,
    header: { Authorization: `Bearer ${token}` },
    success: result => {
      if (result.statusCode === 200) powerupCounts.value = Object.fromEntries(result.data.map(item => [item.code, item.quantity]))
    },
  })
}

function consumePowerup(itemCode, onSuccess) {
  const token = uni.getStorageSync('fruit-player-token')
  if (API_BASE.includes('example.com') || !token) {
    if (powerupCounts.value[itemCode] < 1) return
    powerupCounts.value[itemCode] -= 1
    savePowerups()
    onSuccess()
    return
  }
  uni.request({
    url: `${API_BASE}/api/player/powerups/use`,
    method: 'POST',
    header: { Authorization: `Bearer ${token}` },
    data: { item_code: itemCode, session_no: sessionNo },
    success: result => {
      if (result.statusCode === 200) {
        powerupCounts.value[itemCode] = result.data.quantity
        onSuccess()
      } else uni.showToast({ title: result.data?.error || '道具使用失败', icon: 'none' })
    },
  })
}

function loadEvents() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token || API_BASE.includes('example.com')) return
  uni.request({
    url: `${API_BASE}/api/events`,
    header: { Authorization: `Bearer ${token}` },
    success: result => { if (result.statusCode === 200) events.value = result.data },
  })
}

function claimEvent(event) {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) { uni.showToast({ title: '请先登录', icon: 'none' }); return }
  uni.request({
    url: `${API_BASE}/api/events/${event.id}/claim`,
    method: 'POST',
    header: { Authorization: `Bearer ${token}` },
    success: result => {
      if (result.statusCode === 200) {
        uni.showToast({ title: `已获得 ${result.data.quantity} 个${result.data.title || event.reward_title}`, icon: 'success' })
        loadEvents()
        loadPlayerPowerups()
      } else uni.showToast({ title: result.data?.error || '领取失败', icon: 'none' })
    },
  })
}

function loadRetention() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token || API_BASE.includes('example.com')) return
  uni.request({ url: `${API_BASE}/api/player/retention`, header: { Authorization: `Bearer ${token}` }, success: result => { if (result.statusCode === 200) retention.value = result.data } })
}

function claimCheckin() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return uni.showToast({ title: '请先登录', icon: 'none' })
  uni.request({ url: `${API_BASE}/api/player/checkin`, method: 'POST', header: { Authorization: `Bearer ${token}` }, success: result => {
    if (result.statusCode === 200) { uni.showToast({ title: '签到奖励已到账', icon: 'success' }); loadRetention(); loadPlayerPowerups() }
    else uni.showToast({ title: result.data?.error || '签到失败', icon: 'none' })
  } })
}

function claimTask(task) {
  const token = uni.getStorageSync('fruit-player-token')
  uni.request({ url: `${API_BASE}/api/player/tasks/${task.code}/claim`, method: 'POST', header: { Authorization: `Bearer ${token}` }, success: result => {
    if (result.statusCode === 200) { uni.showToast({ title: '任务奖励已到账', icon: 'success' }); loadRetention(); loadPlayerPowerups() }
    else uni.showToast({ title: result.data?.error || '暂时不能领取', icon: 'none' })
  } })
}

function loadBirthday() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return
  uni.request({ url: `${API_BASE}/api/player/birthday`, header: { Authorization: `Bearer ${token}` }, success: result => {
    if (result.statusCode !== 200) return
    birthdayInfo.value = result.data
    birthdayMonthDay.value = result.data.month_day || ''
    birthdayPickerValue.value = result.data.month_day ? `2000-${result.data.month_day}` : '2000-01-01'
  } })
}

function pickBirthday(event) {
  const [, month, day] = String(event.detail.value || '').split('-')
  if (month && day) birthdayMonthDay.value = `${month}-${day}`
}

function saveBirthday(monthDay = birthdayMonthDay.value) {
  uni.request({ url: `${API_BASE}/api/player/birthday`, method: 'PUT', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, data: { month_day: monthDay || null }, success: result => {
    if (result.statusCode === 200) { uni.showToast({ title: monthDay ? '生日已保存' : '生日已清除', icon: 'success' }); loadBirthday() }
    else uni.showToast({ title: result.data?.error || '保存失败', icon: 'none' })
  } })
}

function claimBirthdayGift() {
  uni.request({ url: `${API_BASE}/api/player/birthday/claim`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, success: result => {
    if (result.statusCode === 200) { const gift = result.data.items.map(item => `${item.icon} ${item.title} ×${item.quantity}`).join('、'); uni.showModal({ title: '生日快乐！', content: `随机礼包已到账：${gift}`, showCancel: false }); loadBirthday(); loadPlayerPowerups() }
    else uni.showToast({ title: result.data?.error || '暂时不能领取', icon: 'none' })
  } })
}

function loadGrowth() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return uni.showToast({ title: '请先登录', icon: 'none' })
  const header = { Authorization: `Bearer ${token}` }
  uni.request({ url: `${API_BASE}/api/player/achievements`, header, success: result => { if (result.statusCode === 200) { achievements.value = result.data.achievements || []; fruitAlbum.value = result.data.album || [] } } })
  uni.request({ url: `${API_BASE}/api/player/daily-challenge`, header, success: result => { if (result.statusCode === 200) dailyChallenge.value = result.data } })
  uni.request({ url: `${API_BASE}/api/announcements`, header, success: result => { if (result.statusCode === 200) announcements.value = result.data || [] } })
}

function claimGrowthReward(path, title) {
  uni.request({ url: `${API_BASE}${path}`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, success: result => {
    if (result.statusCode === 200) { uni.showToast({ title: `${title}已到账`, icon: 'success' }); loadGrowth(); loadPlayerPowerups() }
    else uni.showToast({ title: result.data?.error || '暂时不能领取', icon: 'none' })
  } })
}

function claimAchievementReward(item) { claimGrowthReward(`/api/player/achievements/${item.code}/claim`, '成就奖励') }
function claimChallengeReward() { claimGrowthReward('/api/player/daily-challenge/claim', '挑战奖励') }

function redeemGiftCode() {
  const code = redeemCodeInput.value.trim().toUpperCase()
  if (!code) return uni.showToast({ title: '请输入兑换码', icon: 'none' })
  uni.request({ url: `${API_BASE}/api/player/redeem`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, data: { code }, success: result => {
    if (result.statusCode === 200) { redeemCodeInput.value = ''; uni.showToast({ title: '兑换成功，礼包已到账', icon: 'success' }); loadPlayerPowerups() }
    else uni.showToast({ title: result.data?.error || '兑换失败', icon: 'none' })
  } })
}

function chooseSupportScreenshot() {
  uni.chooseImage({ count: 1, sizeType: ['compressed'], sourceType: ['album', 'camera'], success: result => { supportScreenshot.value = result.tempFilePaths?.[0] || '' } })
}

function submitSupportTicket() {
  const message = supportMessage.value.trim()
  if (!message) return uni.showToast({ title: '请描述遇到的问题', icon: 'none' })
  supportSending.value = true
  const token = uni.getStorageSync('fruit-player-token')
  const done = response => {
    let body = response.data
    if (typeof body === 'string') { try { body = JSON.parse(body) } catch { body = {} } }
    supportSending.value = false
    if (response.statusCode === 201) { supportMessage.value = ''; supportScreenshot.value = ''; uni.showToast({ title: '反馈已提交', icon: 'success' }) }
    else uni.showToast({ title: body?.error || '提交失败，请稍后再试', icon: 'none' })
  }
  if (supportScreenshot.value) uni.uploadFile({ url: `${API_BASE}/api/player/support`, filePath: supportScreenshot.value, name: 'screenshot', formData: { message }, header: { Authorization: `Bearer ${token}` }, success: done, fail: () => { supportSending.value = false; uni.showToast({ title: '上传失败，请检查网络', icon: 'none' }) } })
  else uni.request({ url: `${API_BASE}/api/player/support`, method: 'POST', header: { Authorization: `Bearer ${token}` }, data: { message }, success: done, fail: () => { supportSending.value = false; uni.showToast({ title: '提交失败，请检查网络', icon: 'none' }) } })
}

function loadLeaderboard() {
  if (API_BASE.includes('example.com')) return
  uni.request({ url: `${API_BASE}/api/leaderboard?period=weekly`, success: result => { if (result.statusCode === 200) leaderboard.value = result.data.rows || [] } })
}

function loadFriends() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return uni.showToast({ title: '请先登录', icon: 'none' })
  const header = { Authorization: `Bearer ${token}` }
  uni.request({ url: `${API_BASE}/api/player/friends/leaderboard`, header, success: result => {
    if (result.statusCode === 200) friendLeaderboard.value = result.data
    else uni.showToast({ title: result.data?.error || '好友榜加载失败', icon: 'none' })
  } })
  uni.request({ url: `${API_BASE}/api/player/friends`, header, success: result => { if (result.statusCode === 200) friendRows.value = result.data.friends || [] } })
}

function addFriend() {
  const code = friendCodeInput.value.trim().toUpperCase()
  if (!code) return uni.showToast({ title: '请输入好友码', icon: 'none' })
  uni.request({ url: `${API_BASE}/api/player/friends`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, data: { friend_code: code }, success: result => {
    if (result.statusCode === 201) { friendCodeInput.value = ''; uni.showToast({ title: '好友已添加', icon: 'success' }); loadFriends() }
    else uni.showToast({ title: result.data?.error || '添加好友失败', icon: 'none' })
  } })
}

function removeFriend(friend) {
  uni.showModal({ title: '删除好友', content: `确定将 ${friend.nickname || `玩家 ${friend.id}`} 移出好友榜吗？`, success: result => {
    if (!result.confirm) return
    uni.request({ url: `${API_BASE}/api/player/friends/${friend.id}`, method: 'DELETE', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, success: response => {
      if (response.statusCode === 200) { uni.showToast({ title: '已删除好友', icon: 'success' }); loadFriends() }
      else uni.showToast({ title: response.data?.error || '删除失败', icon: 'none' })
    } })
  } })
}

function copyFriendCode() {
  if (!friendLeaderboard.value.friend_code) return
  uni.setClipboardData({ data: friendLeaderboard.value.friend_code, success: () => uni.showToast({ title: '好友码已复制', icon: 'success' }) })
}

function claimFriendReward() {
  uni.request({ url: `${API_BASE}/api/player/friends/daily-reward/claim`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, success: result => {
    if (result.statusCode === 200) { uni.showToast({ title: '好友榜礼包已到账', icon: 'success' }); loadFriends(); loadPlayerPowerups() }
    else uni.showToast({ title: result.data?.error || '暂时不能领取', icon: 'none' })
  } })
}

function requestDeletion() {
  uni.showModal({ title: '申请注销账号', content: '提交后运营人员会核实并按隐私政策处理账号数据。确定提交吗？', success: result => {
    if (!result.confirm) return
    uni.request({ url: `${API_BASE}/api/player/deletion-request`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, success: response => uni.showToast({ title: response.data?.message || response.data?.error || '提交失败', icon: response.statusCode === 202 ? 'success' : 'none' }) })
  } })
}

function openPrivacy() { uni.navigateTo({ url: '/pages/privacy/index' }) }

function refreshStamina() {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return
  uni.request({
    url: `${API_BASE}/api/player/status`,
    header: { Authorization: `Bearer ${token}` },
    success: result => {
      if (result.statusCode !== 200) return
      stamina.value = result.data.stamina
      firstChargeClaimed.value = Boolean(result.data.first_charge_claimed)
      staminaMax.value = result.data.stamina_max
      regularStaminaCost.value = result.data.regular_stamina_per_game || result.data.stamina_per_game
      staminaUnlimitedUntil.value = result.data.stamina_unlimited_until || ''
      adPassesToday.value = Number(result.data.ad_stamina_passes_today) || 0
      updateStaminaPassClock()
      staminaRegen.value = result.data.regen_amount
      regenIntervalHours.value = result.data.regen_interval_hours
    },
  })
}

function finishSession() {
  sessionFinished = true
  uni.removeStorageSync(activeRoundStorageKey)
  const token = uni.getStorageSync('fruit-player-token')
  if (!token || !sessionNo) return
  uni.request({
    url: `${API_BASE}/api/game/sessions/${sessionNo}/finish`,
    method: 'POST',
    header: { Authorization: `Bearer ${token}` },
    data: { score: score.value, steps_used: Math.max(0, 25 + rewardedSteps.value - steps.value), max_fruit_level: maxFruitLevel.value },
    success: result => {
      if (result.statusCode !== 200) uni.showToast({ title: result.data?.error || '对局没有计入排行榜', icon: 'none' })
    },
  })
}

function updateStaminaPassClock() {
  const remain = Math.max(0, new Date(staminaUnlimitedUntil.value || 0).getTime() - Date.now())
  staminaBoostMinutesLeft.value = Math.ceil(remain / 60000)
  staminaCost.value = remain > 0 ? 0 : regularStaminaCost.value
}

function watchAdForStaminaPass() {
  if (watchingStaminaPassAd.value) return
  if (!adStaminaPass.value.enabled || !adStaminaPass.value.ad_unit_id) return uni.showToast({ title: '无限体力广告位尚未配置', icon: 'none' })
  if (adPassesToday.value >= adStaminaPass.value.daily_limit) return uni.showToast({ title: '今天的广告次数已用完', icon: 'none' })
  if (typeof uni.createRewardedVideoAd !== 'function') return uni.showToast({ title: '当前基础库不支持激励视频', icon: 'none' })
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return uni.showToast({ title: '请先登录后再看广告', icon: 'none' })
  watchingStaminaPassAd.value = true
  const ad = uni.createRewardedVideoAd({ adUnitId: adStaminaPass.value.ad_unit_id })
  ad.onClose(result => {
    watchingStaminaPassAd.value = false
    if (!result?.isEnded) return uni.showToast({ title: '完整观看广告后才能领取', icon: 'none' })
    const rewardId = `${Date.now()}-${Math.random().toString(36).slice(2)}`
    uni.request({
      url: `${API_BASE}/api/player/ad-stamina-pass`,
      method: 'POST',
      header: { Authorization: `Bearer ${token}` },
      data: { reward_id: rewardId },
      success: response => {
        if (response.statusCode !== 200) return uni.showToast({ title: response.data?.error || '广告奖励领取失败', icon: 'none' })
        staminaUnlimitedUntil.value = response.data.stamina_unlimited_until
        adPassesToday.value = response.data.used_today
        updateStaminaPassClock()
        uni.showToast({ title: `已获得 ${response.data.reward_minutes} 分钟免体力`, icon: 'success' })
      },
      fail: () => uni.showToast({ title: '奖励请求失败，请稍后刷新状态', icon: 'none' }),
    })
  })
  ad.onError(() => { watchingStaminaPassAd.value = false; uni.showToast({ title: '广告暂时无法播放', icon: 'none' }) })
  ad.show().catch(() => ad.load().then(() => ad.show()).catch(() => { watchingStaminaPassAd.value = false; uni.showToast({ title: '广告暂时无法播放', icon: 'none' }) }))
}

function loadSponsoredAd() {
  if (API_BASE.includes('example.com')) return
  uni.request({
    url: `${API_BASE}/api/ads/serve?placement=home_sponsor`,
    success: result => {
      if (result.statusCode !== 200 || !result.data?.ad) { sponsoredAd.value = null; return }
      sponsoredAd.value = result.data.ad
      setTimeout(() => {
        if (sponsoredAd.value?.delivery_id === result.data.ad.delivery_id) uni.request({ url: `${API_BASE}/api/ads/${result.data.ad.delivery_id}/impression`, method: 'POST' })
      }, 350)
    },
  })
}

function openSponsoredAd() {
  const ad = sponsoredAd.value
  if (!ad) return
  const navigate = () => {
    if (!ad.target_app_id) return uni.showToast({ title: '该广告暂时没有跳转目标', icon: 'none' })
    uni.navigateToMiniProgram({ appId: ad.target_app_id, path: ad.target_path || '', fail: () => uni.showToast({ title: '暂时无法打开广告目标', icon: 'none' }) })
  }
  uni.request({ url: `${API_BASE}/api/ads/${ad.delivery_id}/click`, method: 'POST', complete: navigate })
}

function loginPlayer() {
  if (API_BASE.includes('example.com')) return
  uni.login({
    provider: 'weixin',
    success: result => {
      if (!result.code) return
      uni.request({
        url: `${API_BASE}/api/auth/wechat`,
        method: 'POST',
        data: { code: result.code },
        success: response => {
          if (response.statusCode === 200 && response.data.token) {
            uni.setStorageSync('fruit-player-token', response.data.token)
            loadPlayerPowerups()
            loadEvents()
            loadRetention()
            refreshStamina()
            resumeExistingGame()
          }
        },
      })
    },
  })
}

function buyStamina(product) {
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return uni.showToast({ title: '微信登录中，请稍后', icon: 'none' })
  uni.request({ url: `${API_BASE}/api/orders`, method: 'POST', header: { Authorization: `Bearer ${token}` }, data: { product_id: product.id }, success: result => {
    if (result.statusCode !== 200) return uni.showModal({ title: '暂时不能支付', content: result.data?.error || '请稍后重试或联系运营人员。', showCancel: false })
    currentOrderNo.value = result.data.order_no
    currentOrderStatus.value = 'pending'
    uni.requestPayment({ ...result.data.payment, success: () => pollOrderStatus(result.data.order_no), fail: paymentError => { if (!String(paymentError.errMsg || '').includes('cancel')) uni.showToast({ title: '支付没有完成', icon: 'none' }) } })
  }, fail: () => uni.showToast({ title: '无法连接支付服务', icon: 'none' }) })
}

function pollOrderStatus(orderNo, attempt = 0) {
  const token = uni.getStorageSync('fruit-player-token')
  uni.request({ url: `${API_BASE}/api/orders/${orderNo}`, header: { Authorization: `Bearer ${token}` }, success: result => {
    if (result.statusCode === 200 && result.data.status === 'paid') {
      currentOrderStatus.value = 'paid'
      refreshStamina()
      loadPlayerPowerups()
      uni.showToast({ title: '支付成功，礼包已到账', icon: 'success' })
      return
    }
    if (result.statusCode === 200) currentOrderStatus.value = result.data.status
    if (attempt < 12) setTimeout(() => pollOrderStatus(orderNo, attempt + 1), 1500)
    else uni.showToast({ title: '正在等待支付通知，可稍后刷新订单状态', icon: 'none', duration: 3000 })
  }, fail: () => { if (attempt < 12) setTimeout(() => pollOrderStatus(orderNo, attempt + 1), 1500) } })
}

function requestRefund() {
  if (!currentOrderNo.value || currentOrderStatus.value !== 'paid') return uni.showToast({ title: '当前没有可申请退款的已支付订单', icon: 'none' })
  uni.showModal({ title: '申请退款', content: `为订单 ${currentOrderNo.value} 提交全额退款申请？运营人员会先核对微信支付记录。`, success: result => {
    if (!result.confirm) return
    uni.request({ url: `${API_BASE}/api/player/orders/${currentOrderNo.value}/refund`, method: 'POST', header: { Authorization: `Bearer ${uni.getStorageSync('fruit-player-token')}` }, data: { reason: '玩家在小程序申请退款' }, success: response => uni.showToast({ title: response.statusCode === 202 ? '退款申请已提交' : response.data?.error || '提交失败', icon: response.statusCode === 202 ? 'success' : 'none' }) })
  } })
}

function reviveByAd() {
  if (!rewardedAdUnitId.value) return uni.showToast({ title: '请先在管理后台绑定激励广告位', icon: 'none' })
  if (!sessionNo || !sessionFinished) return uni.showToast({ title: '当前对局暂时不能复活', icon: 'none' })
  if (typeof uni.createRewardedVideoAd !== 'function') return uni.showToast({ title: '当前基础库不支持激励视频', icon: 'none' })
  const token = uni.getStorageSync('fruit-player-token')
  if (!token) return uni.showToast({ title: '请先登录后再复活', icon: 'none' })
  const ad = uni.createRewardedVideoAd({ adUnitId: rewardedAdUnitId.value })
  ad.onClose(result => {
    if (!result?.isEnded) return uni.showToast({ title: '完整观看广告后才能复活', icon: 'none' })
    uni.request({
      url: `${API_BASE}/api/player/ad-revive`,
      method: 'POST',
      header: { Authorization: `Bearer ${token}` },
      data: { session_no: sessionNo },
      success: response => {
        if (response.statusCode !== 200) return uni.showToast({ title: response.data?.error || '复活失败', icon: 'none' })
        const grant = Math.max(1, Number(response.data.reward_steps) || 5)
        rewardedSteps.value += grant
        steps.value += grant
        sessionFinished = false
        gameOver.value = false
        blockedReason.value = ''
        paused.value = false
        previous = 0
        saveActiveRound(true)
        raf = canvasNode.requestAnimationFrame(frame)
        uni.showToast({ title: `复活成功，增加 ${grant} 步`, icon: 'success' })
      },
      fail: () => uni.showToast({ title: '复活请求失败，请检查网络', icon: 'none' }),
    })
  })
  ad.onError(() => uni.showToast({ title: '广告暂时无法播放，请稍后再试', icon: 'none' }))
  ad.show().catch(() => ad.load().then(() => ad.show()).catch(() => uni.showToast({ title: '广告暂时无法播放', icon: 'none' })))
}

onReady(() => { sizeCanvas(); fetchCatalog(); loginPlayer(); loadSponsoredAd(); staminaPassTimer = setInterval(updateStaminaPassClock, 30000) })
onHide(() => saveActiveRound(true))
onShow(() => {
  if (!API_BASE.includes('example.com')) {
    refreshStamina()
    loadEvents()
    loadPlayerPowerups()
    loadRetention()
  }
})
onUnmounted(() => { if (canvasNode && raf) canvasNode.cancelAnimationFrame(raf); clearTimeout(powerupMessageTimer); clearInterval(staminaPassTimer) })
</script>

<template>
  <view class="screen">
    <view class="heading"><view><text class="title">🍊 果果碰碰乐</text><text class="subtitle">相同水果碰在一起，就会长大一圈！</text><view class="stamina"><text>体力 {{ stamina }} / {{ staminaMax }}</text><view class="stamina-track"><view class="stamina-fill" :style="{ width: `${staminaMax ? stamina / staminaMax * 100 : 0}%` }" /></view><text class="stamina-note">{{ staminaBoostMinutesLeft ? `免体力剩余 ${Math.floor(staminaBoostMinutesLeft / 60)} 小时 ${staminaBoostMinutesLeft % 60} 分钟` : `每局 ${regularStaminaCost} 点 · 每 ${regenIntervalHours} 小时恢复 ${staminaRegen} 点` }}</text><button v-if="adStaminaPass.enabled && adStaminaPass.ad_unit_id" class="stamina-ad-button" :disabled="watchingStaminaPassAd || adPassesToday >= adStaminaPass.daily_limit" @tap="watchAdForStaminaPass">{{ watchingStaminaPassAd ? '广告播放中…' : adPassesToday >= adStaminaPass.daily_limit ? '今日广告次数已用完' : `看广告免体力 ${adStaminaPass.reward_minutes} 分钟（今日 ${adPassesToday}/${adStaminaPass.daily_limit}）` }}</button></view></view><view class="score"><text class="label">得分</text><text class="value">{{ score }}</text></view></view>
    <view v-if="sponsoredAd" class="sponsor-card" @tap="openSponsoredAd"><image v-if="sponsoredAd.image_url" class="sponsor-image" :src="sponsoredAd.image_url" mode="aspectFill" /><view class="sponsor-copy"><text class="sponsor-label">推广</text><text class="sponsor-title">{{ sponsoredAd.title }}</text><text v-if="sponsoredAd.text" class="sponsor-text">{{ sponsoredAd.text }}</text></view><text class="sponsor-arrow">查看 ›</text></view>
    <view class="difficulty-row"><text class="difficulty-label">难度</text><button :class="['difficulty-button', { active: difficulty === 'easy' }]" @tap="setDifficulty('easy')">轻松</button><button :class="['difficulty-button', { active: difficulty === 'normal' }]" @tap="setDifficulty('normal')">标准</button><button :class="['difficulty-button', { active: difficulty === 'hard' }]" @tap="setDifficulty('hard')">挑战</button><text class="difficulty-note">{{ difficulty === 'easy' ? '小水果 · 慢速' : difficulty === 'hard' ? '大水果 · 快速' : '经典节奏' }}</text></view>
    <view class="retention-actions"><button class="soft" @tap="retentionOpen = true; loadRetention(); loadBirthday()">每日签到 / 任务</button><button class="soft" @tap="leaderboardOpen = true; loadLeaderboard()">本周排行榜</button><button class="soft" @tap="friendsOpen = true; loadFriends()">好友日榜</button><button class="soft" @tap="growthOpen = true; loadGrowth()">成就 / 公告 / 兑换码</button></view>
    <view class="board-wrap"><canvas id="game-canvas" canvas-id="game-canvas" type="2d" class="board" @touchstart="handleTouch" @touchmove="handleTouch" @touchend="drop" />
      <view v-if="showTutorial" class="veil tutorial-veil"><view class="dialog"><text class="dialog-title">新手玩法</text><text class="dialog-copy">按住并移动瞄准，松手投放水果。相同水果会合成更大的水果，别让水果堆过虚线。</text><text class="dialog-copy">正式局开局扣 {{ staminaCost }} 点；可以先免费练习一局。</text><button class="primary" @tap="dismissTutorial">知道了</button></view></view>
      <view v-if="!showTutorial && !gameStarted && !gameOver" class="veil"><view class="dialog"><text class="dialog-title">准备好了吗？</text><text class="dialog-copy">开始一局消耗 {{ staminaCost }} 点体力 · 当前 {{ stamina }} / {{ staminaMax }}</text><button class="primary" :disabled="stamina < staminaCost" @tap="resetGame">开始正式游戏</button><button v-if="!practiceUsed" class="soft" @tap="startFreePractice">免费练习一局（不扣体力）</button><button v-if="stamina < staminaCost" class="soft" @tap="storeOpen = true">补充体力</button></view></view>
      <view v-if="gameOver" class="veil"><view class="dialog"><text class="dialog-title">{{ blockedReason || '果篮满啦！' }}</text><text class="dialog-copy">本局得分 {{ score }} · 体力 {{ stamina }} / {{ staminaMax }}</text><text v-if="!blockedReason" class="dialog-copy">本局开始时已扣体力，结束不会再扣。再玩一局会扣 {{ staminaCost }} 点。</text><button v-if="!blockedReason" class="primary" @tap="reviveByAd">看广告复活</button><button class="soft" open-type="share">分享战绩</button><button class="soft" @tap="storeOpen = true">补充体力</button><button v-if="!blockedReason" class="text-button" @tap="resetGame">再玩一局（扣 {{ staminaCost }} 点）</button><button class="text-button" @tap="returnToLobby">回到准备界面</button></view></view>
      <view v-if="paused && !gameOver" class="veil"><view class="dialog"><text class="dialog-title">已暂停</text><button class="primary" @tap="paused = false">继续游戏</button></view></view>
    </view>
    <view class="toolbar"><view class="preview">下一个 <text>{{ fruits[next].emoji }}</text></view><view class="steps">剩余步数 <b>{{ steps }}</b></view><button class="soft pause" :disabled="!gameStarted || gameOver" @tap="paused = !paused">{{ paused ? '继续' : '暂停' }}</button><button class="primary restart" :disabled="gameStarted && !gameOver" @tap="resetGame">{{ gameStarted && !gameOver ? '游戏中' : gameOver ? `再玩一局 · 扣 ${staminaCost} 点` : '开始游戏' }}</button></view>
    <view class="powerup-panel"><view class="powerup-head"><text class="powerup-title">道具</text><view class="powerup-actions"><button class="refill" @tap="activityOpen = true">🎁 活动 {{ unclaimedEvents }}</button><button class="refill" @tap="refillPowerupsDemo">试玩补充</button></view></view><view class="powerup-list"><button v-for="item in powerupDefinitions" :key="item.id" :class="['powerup-button', { selected: selectedPowerup === item.id }]" :disabled="powerupCounts[item.id] < 1 || gameOver || paused" @tap="choosePowerup(item.id)"><text class="powerup-icon">{{ item.emoji }}</text><text>{{ item.name }}</text><text class="powerup-count">×{{ powerupCounts[item.id] }}</text></button></view><text class="powerup-hint">{{ powerupMessage || '锤子点一个水果，炸弹清除附近水果，冰冻停止下落 5 秒。' }}</text><view v-if="freezeLeft > 0" class="freeze-track"><view class="freeze-fill" :style="{ width: `${freezeLeft / 50}%` }" /></view></view>
    <view class="tip">每局开始扣 {{ staminaCost }} 点，通关不额外扣。体力每小时恢复 {{ staminaRegen }} 点，最高 {{ staminaMax }} 点。</view>
    <ad v-if="bannerAdUnitId" :unit-id="bannerAdUnitId" ad-type="banner" ad-theme="white" />
      <view v-if="storeOpen" class="veil store-veil"><view class="dialog store-dialog"><text class="dialog-title">补充体力</text><text class="dialog-copy">体力最高 {{ staminaMax }} 点，首充礼包每个账号限购一次。</text><view v-for="product in visibleCatalog" :key="product.id" class="product-row"><view><text class="product-name">{{ product.is_first_charge ? '🎁 首充大礼包 · ' : '' }}{{ product.title }}</text><text class="product-info">+{{ product.stamina_amount }} 体力 · ¥{{ (product.price_fen / 100).toFixed(2) }}</text><text v-if="product.bonus_items?.length" class="product-info">赠送：{{ product.bonus_items.map(item => `${item.icon} ×${item.quantity}`).join(' ') }}</text></view><button class="primary small" @tap="buyStamina(product)">购买</button></view><view v-if="currentOrderNo" class="order-status"><text>最近订单：{{ currentOrderNo }}</text><text>状态：{{ currentOrderStatus }}</text><button v-if="currentOrderStatus === 'paid'" class="text-button" @tap="requestRefund">申请退款</button></view><text v-if="!visibleCatalog.length" class="dialog-copy">{{ firstChargeClaimed ? '首充奖励已领取' : '连接服务端后显示可售礼包' }}</text><button class="text-button" @tap="storeOpen = false">关闭</button></view></view>
    <view v-if="activityOpen" class="veil activity-veil"><view class="dialog activity-dialog"><text class="dialog-title">活动福利</text><text class="dialog-copy">领取的道具会保存到你的账号。</text><view v-for="event in events" :key="event.id" class="event-card"><view class="event-copy"><text class="event-name">{{ event.title }}</text><text class="event-description">{{ event.description }}</text><text class="event-reward">奖励：{{ event.reward_title }} × {{ event.reward_quantity }} · {{ event.claim_mode === 'daily' ? '每天一次' : '每人一次' }}</text></view><button class="primary event-claim" :disabled="event.claimed" @tap="claimEvent(event)">{{ event.claimed ? '已领取' : '领取' }}</button></view><text v-if="!events.length" class="dialog-copy">当前没有进行中的活动</text><button class="text-button" @tap="activityOpen = false">关闭</button></view></view>
    <view v-if="retentionOpen" class="veil activity-veil"><view class="dialog activity-dialog"><text class="dialog-title">每日签到与任务</text><text class="dialog-copy">连续签到 {{ retention.streak }} 天 · 今日签到奖励 {{ retention.checkin_reward.icon }} × {{ retention.checkin_reward.quantity }}</text><button class="primary full-button" :disabled="retention.checked_in" @tap="claimCheckin">{{ retention.checked_in ? '今日已签到' : '立即签到' }}</button><view v-for="task in retention.tasks" :key="task.code" class="event-card"><view class="event-copy"><text class="event-name">{{ task.title }}</text><text class="event-description">进度 {{ task.progress }} / {{ task.target }} · 奖励 {{ task.reward_icon }} × {{ task.reward_quantity }}</text></view><button class="primary event-claim" :disabled="task.claimed || !task.complete" @tap="claimTask(task)">{{ task.claimed ? '已领取' : task.complete ? '领取' : '进行中' }}</button></view><text class="section-label">生日礼包</text><text class="dialog-copy">只保存生日月日，不保存年份；保存即用于生日礼包，每年生日可随机领一份。</text><picker mode="date" :value="birthdayPickerValue" start="2000-01-01" end="2000-12-31" @change="pickBirthday"><view class="birthday-picker">{{ birthdayMonthDay || '选择生日月日' }}</view></picker><button class="primary full-button" @tap="saveBirthday()">保存生日</button><button v-if="birthdayMonthDay" class="text-button" @tap="saveBirthday('')">清除生日</button><button v-if="birthdayInfo.is_birthday && !birthdayInfo.claimed && birthdayInfo.reward_available" class="primary full-button" @tap="claimBirthdayGift">🎂 领取今日生日随机礼包</button><text v-else-if="birthdayInfo.is_birthday && birthdayInfo.claimed" class="dialog-copy">今年的生日礼包已领取</text><text class="dialog-copy">节日随机礼包会在活动开放时显示在活动福利里。</text><button class="text-button" @tap="openPrivacy">隐私说明</button><button class="text-button" @tap="requestDeletion">申请注销账号</button><button class="text-button" @tap="retentionOpen = false">关闭</button></view></view>
    <view v-if="growthOpen" class="veil activity-veil"><view class="dialog activity-dialog growth-dialog"><text class="dialog-title">成就、挑战与活动</text><text class="section-label">每日挑战</text><text class="dialog-copy">今日最高 {{ dailyChallenge.best_score || 0 }} / {{ dailyChallenge.target }} 分 · 奖励 {{ dailyChallenge.reward_icon }} {{ dailyChallenge.reward_title }} ×{{ dailyChallenge.reward_quantity }}</text><button class="primary full-button" :disabled="!dailyChallenge.complete || dailyChallenge.claimed" @tap="claimChallengeReward">{{ dailyChallenge.claimed ? '今日已领取' : dailyChallenge.complete ? '领取挑战奖励' : '继续挑战' }}</button><text class="section-label">成就</text><view v-for="item in achievements" :key="item.code" class="event-card"><view class="event-copy"><text class="event-name">{{ item.reward_icon }} {{ item.title }}</text><text class="event-description">{{ item.description }} · {{ item.progress }} / {{ item.target }}</text></view><button class="primary event-claim" :disabled="!item.complete || item.claimed" @tap="claimAchievementReward(item)">{{ item.claimed ? '已领取' : item.complete ? '领取' : '进行中' }}</button></view><text class="section-label">水果图鉴</text><view class="fruit-album"><view v-for="fruit in fruitAlbum" :key="fruit.level" :class="['album-fruit', { locked: !fruit.unlocked }]"><text>{{ fruit.unlocked ? fruit.emoji : '❔' }}</text><small>{{ fruit.unlocked ? `Lv.${fruit.level + 1}` : '未解锁' }}</small></view></view><text class="section-label">兑换礼包码</text><view class="friend-add"><input v-model="redeemCodeInput" maxlength="32" placeholder="输入兑换码" /><button class="primary" @tap="redeemGiftCode">兑换</button></view><text class="section-label">游戏公告</text><view v-for="notice in announcements" :key="notice.id" class="event-card announcement-card"><view class="event-copy"><text class="event-name">{{ notice.title }}</text><text class="event-description">{{ notice.body }}</text></view></view><text v-if="!announcements.length" class="dialog-copy">暂无公告</text><text class="section-label">问题反馈</text><textarea v-model="supportMessage" class="support-input" maxlength="2000" placeholder="描述你遇到的问题或建议" /><view class="support-actions"><button class="soft" @tap="chooseSupportScreenshot">{{ supportScreenshot ? '更换截图' : '添加截图' }}</button><image v-if="supportScreenshot" class="support-thumb" :src="supportScreenshot" mode="aspectFill" /><button class="primary" :disabled="supportSending" @tap="submitSupportTicket">{{ supportSending ? '提交中…' : '提交反馈' }}</button></view><button class="text-button" @tap="growthOpen = false">关闭</button></view></view>
    <view v-if="leaderboardOpen" class="veil activity-veil"><view class="dialog activity-dialog"><text class="dialog-title">本周排行榜</text><view v-for="(row,index) in leaderboard" :key="row.id" class="rank-row"><text>#{{ index + 1 }} {{ row.nickname || `玩家 ${row.id}` }}</text><b>{{ row.best_score }} 分</b></view><text v-if="!leaderboard.length" class="dialog-copy">本周还没有已完成的对局</text><button class="text-button" @tap="leaderboardOpen = false">关闭</button></view></view>
    <view v-if="friendsOpen" class="veil activity-veil"><view class="dialog activity-dialog friends-dialog"><text class="dialog-title">好友每日榜</text><text class="dialog-copy">你的好友码：{{ friendLeaderboard.friend_code || '加载中' }}</text><button class="soft full-button" @tap="copyFriendCode">复制好友码</button><view class="friend-add"><input v-model="friendCodeInput" maxlength="12" placeholder="输入好友的 12 位好友码" /><button class="primary" @tap="addFriend">添加</button></view><text class="section-label">今日排行 · {{ friendRows.length + 1 }} 人</text><view v-for="(row,index) in friendLeaderboard.today" :key="row.id" class="rank-row"><text>#{{ index + 1 }} {{ Number(row.id) === Number(friendLeaderboard.player_id) ? '我' : (row.nickname || `玩家 ${row.id}`) }}</text><b>{{ row.best_score }} 分</b></view><text v-if="!friendLeaderboard.today.length" class="dialog-copy">今天还没有完成对局，开始玩一局冲榜吧。</text><text class="section-label">昨天的第一名</text><text class="dialog-copy">{{ friendLeaderboard.yesterday_winner ? `${friendLeaderboard.yesterday_winner.nickname || `玩家 ${friendLeaderboard.yesterday_winner.id}`} · ${friendLeaderboard.yesterday_winner.best_score} 分` : '昨天还没有有效成绩' }}</text><text class="dialog-copy">第一名礼包：{{ friendLeaderboard.reward_items.map(item => `${item.icon} ${item.title} ×${item.quantity}`).join('、') || '礼包' }}</text><button v-if="friendLeaderboard.yesterday_is_me && !friendLeaderboard.yesterday_reward_claimed" class="primary full-button" @tap="claimFriendReward">领取昨日第一名礼包</button><text v-else-if="friendLeaderboard.yesterday_is_me" class="dialog-copy">昨日礼包已领取</text><text class="section-label">好友列表</text><view v-for="friend in friendRows" :key="friend.id" class="friend-row"><text>{{ friend.nickname || `玩家 ${friend.id}` }}</text><button class="text-button" @tap="removeFriend(friend)">删除</button></view><text v-if="!friendRows.length" class="dialog-copy">添加好友后，你们会出现在彼此的日榜中。</text><button class="text-button" @tap="friendsOpen = false">关闭</button></view></view>
  </view>
</template>

<style scoped>
  .powerup-actions{display:flex;align-items:center;gap:8rpx}.retention-actions{display:flex;flex-wrap:wrap;gap:12rpx;margin:10rpx 0}.retention-actions button{flex:1 1 42%;font-size:22rpx}.activity-veil{z-index:3}.tutorial-veil{z-index:4}.activity-dialog{max-height:78vh;overflow:auto}.friends-dialog{width:90%;box-sizing:border-box}.growth-dialog{width:92%;box-sizing:border-box}.fruit-album{display:grid;grid-template-columns:repeat(5,1fr);gap:8rpx;margin:10rpx 0}.album-fruit{display:flex;min-height:88rpx;flex-direction:column;align-items:center;justify-content:center;border:1rpx solid #e7d1a8;border-radius:12rpx;background:#fff9ec}.album-fruit text{font-size:34rpx}.album-fruit small{margin-top:2rpx;color:#896846;font-size:17rpx}.album-fruit.locked{opacity:.55;filter:grayscale(1)}.support-input{width:100%;height:150rpx;box-sizing:border-box;padding:14rpx;border:1rpx solid #e0c99d;border-radius:12rpx;background:#fffaf0;color:#61452e;font-size:22rpx}.support-actions{display:flex;align-items:center;gap:10rpx;margin:10rpx 0}.support-actions button{width:auto;margin:0}.support-thumb{width:72rpx;height:72rpx;border-radius:8rpx}.birthday-picker{margin:8rpx 0;padding:16rpx;border:1rpx solid #e0c99d;border-radius:12rpx;background:#fffaf0;color:#61452e;text-align:center;font-size:24rpx}.friend-add{display:flex;align-items:center;gap:12rpx;margin:12rpx 0}.friend-add input{flex:1;min-width:0;height:68rpx;padding:0 16rpx;border:1rpx solid #e0c99d;border-radius:12rpx;background:#fffaf0;color:#61452e;font-size:23rpx}.friend-add button{width:auto;margin:0;padding:10rpx 22rpx}.section-label{display:block;margin:16rpx 0 5rpx;color:#a4512c;font-size:23rpx;font-weight:700}.friend-row{display:flex;align-items:center;justify-content:space-between;padding:8rpx 0;border-bottom:1rpx solid #ead8b8;color:#68462e;font-size:23rpx}.friend-row .text-button{width:auto;margin:0;padding:5rpx 12rpx}.event-card{display:flex;align-items:center;justify-content:space-between;gap:12rpx;padding:14rpx 0;border-top:1rpx solid #e8d2a8;text-align:left}.event-copy{flex:1}.event-name,.event-description,.event-reward{display:block}.event-name{color:#6f4b31;font-size:25rpx;font-weight:700}.event-description,.event-reward{margin-top:4rpx;color:#896846;font-size:20rpx}.event-claim{width:auto;margin:0;padding:8rpx 19rpx;font-size:22rpx}.event-claim[disabled]{opacity:.55}.full-button{width:100%;margin:10rpx 0}.rank-row{display:flex;justify-content:space-between;padding:14rpx 0;border-bottom:1rpx solid #ead8b8;color:#68462e;font-size:24rpx}.order-status{margin:18rpx 0;padding:14rpx;border:1rpx solid #e8d8b8;border-radius:12rpx}.order-status text{display:block;margin:4rpx 0;color:#68462e;font-size:22rpx}.stamina-ad-button{display:block;width:auto;margin:10rpx 0 0;padding:8rpx 16rpx;border:1rpx solid #e69740;border-radius:16rpx;background:#fff4d8;color:#9d4c28;font-size:21rpx}.stamina-ad-button[disabled]{opacity:.55}.sponsor-card{display:flex;align-items:center;gap:14rpx;margin:12rpx 0;padding:12rpx;border:1rpx solid #ead7b4;border-radius:18rpx;background:#fff9eb}.sponsor-image{width:84rpx;height:84rpx;border-radius:12rpx;background:#f1e3c7}.sponsor-copy{display:flex;flex:1;flex-direction:column}.sponsor-label{color:#a16b35;font-size:18rpx}.sponsor-title{margin:3rpx 0;color:#5f402c;font-size:24rpx;font-weight:700}.sponsor-text{color:#886b4b;font-size:20rpx}.sponsor-arrow{color:#a15b2c;font-size:21rpx}
</style>
