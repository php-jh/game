<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'

const stage = ref(null)
const canvas = ref(null)
const score = ref(0)
const current = ref(0)
const next = ref(0)
const gameOver = ref(false)
const gameOverReason = ref('')
const gameStarted = ref(false)
const showTutorial = ref(!localStorage.getItem('fruit-bump-tutorial-seen'))
const practiceUsed = ref(localStorage.getItem('fruit-bump-practice-used') === 'yes')
const practiceRound = ref(false)
const aim = ref(0)
const dragging = ref(false)
const paused = ref(false)
const combo = ref(0)
const bestScore = ref(Number(localStorage.getItem('fruit-bump-best') || 0))
const heldFruit = ref(null)
const holdUsed = ref(false)
const staminaMax = 100
const staminaPerGame = 10
const staminaRegen = 10
const staminaData = (() => {
  try {
    const stored = JSON.parse(localStorage.getItem('fruit-bump-stamina') || 'null')
    if (!stored) return { value: staminaMax, updatedAt: Date.now() }
    const hours = Math.max(0, Math.floor((Date.now() - stored.updatedAt) / 3600000))
    const value = Math.min(staminaMax, Number(stored.value || 0) + hours * staminaRegen)
    const updatedAt = value >= staminaMax ? Date.now() : Number(stored.updatedAt || Date.now()) + hours * 3600000
    return { value, updatedAt }
  } catch {
    return { value: staminaMax, updatedAt: Date.now() }
  }
})()
const stamina = ref(staminaData.value)
const staminaUpdatedAt = ref(staminaData.updatedAt)
const staminaNotice = ref('')
const isStaminaFull = computed(() => stamina.value >= staminaMax)
const staminaStatus = computed(() => isStaminaFull.value ? '体力已满，可连续玩 10 局' : `还差 ${staminaMax - stamina.value} 点满体力`)
const showStaminaStore = ref(false)
const staminaProducts = ref([
  { title: '体力补充包', stamina_amount: 10, price_fen: 100 },
  { title: '畅玩体力包', stamina_amount: 35, price_fen: 300 },
])
const staminaPercent = computed(() => Math.max(0, Math.min(100, stamina.value / staminaMax * 100)))
const powerupDefinitions = [
  { id: 'hammer', name: '锤子', emoji: '🔨', hint: '敲掉一个水果', starting: 3 },
  { id: 'bomb', name: '炸弹', emoji: '💣', hint: '清除附近水果', starting: 2 },
  { id: 'freeze', name: '冰冻', emoji: '❄️', hint: '冻结 5 秒', starting: 2 },
]
function loadPowerupCounts() {
  try {
    const saved = JSON.parse(localStorage.getItem('fruit-bump-powerups') || 'null')
    return Object.fromEntries(powerupDefinitions.map(item => [item.id, Math.max(0, Number(saved?.[item.id] ?? item.starting))]))
  } catch {
    return Object.fromEntries(powerupDefinitions.map(item => [item.id, item.starting]))
  }
}
const powerupCounts = ref(loadPowerupCounts())
const selectedPowerup = ref(null)
const powerupMessage = ref('')
const freezeLeft = ref(0)
const freezePercent = computed(() => Math.max(0, Math.min(100, freezeLeft.value / 5000 * 100)))
const showActivities = ref(false)
const activities = [
  { id: 'welcome', title: '新手见面礼', description: '领取一组锤子道具，熟悉游戏玩法。', item: 'hammer', quantity: 3, mode: 'once' },
  { id: 'daily', title: '每日道具礼', description: '每天都能领取一个炸弹。', item: 'bomb', quantity: 1, mode: 'daily' },
]
function loadActivityClaims() {
  try { return JSON.parse(localStorage.getItem('fruit-bump-activity-claims') || '{}') } catch { return {} }
}
const activityClaims = ref(loadActivityClaims())
const availableActivityCount = computed(() => activities.filter(activity => !isActivityClaimed(activity)).length)
let powerupMessageTimer
const difficulty = ref('normal')
const difficultySettings = {
  easy: { name: '轻松', gravity: 0.17, dangerRatio: 0.19, description: '水果偏小，下落较慢' },
  normal: { name: '标准', gravity: 0.23, dangerRatio: 0.25, description: '经典节奏' },
  hard: { name: '挑战', gravity: 0.31, dangerRatio: 0.31, description: '水果偏大，下落较快' },
}
const difficultyOptions = Object.entries(difficultySettings).map(([key, value]) => ({ key, name: value.name }))
const difficultyConfig = computed(() => difficultySettings[difficulty.value])
const finalScore = computed(() => score.value)
const activeRoundStorageKey = 'fruit-bump-active-round-v1'

const fruits = [
  { emoji: '🍒', radius: 15, points: 2 },
  { emoji: '🍓', radius: 19, points: 4 },
  { emoji: '🍇', radius: 23, points: 7 },
  { emoji: '🍊', radius: 27, points: 10 },
  { emoji: '🍎', radius: 32, points: 15 },
  { emoji: '🍐', radius: 37, points: 22 },
  { emoji: '🍑', radius: 43, points: 30 },
  { emoji: '🍍', radius: 49, points: 42 },
  { emoji: '🥥', radius: 56, points: 58 },
  { emoji: '🍉', radius: 64, points: 80 },
]

let context
let width = 0
let height = 0
let items = []
let particles = []
let animationId
let previousTime = 0
let pointerActive = false
let lastMergeTime = 0
let comboRemaining = 0
let staminaTimer
let staminaNoticeTimer
let lastActiveRoundSaveAt = 0

function randomFruit() {
  if (difficulty.value === 'easy') return Math.random() < 0.82 ? Math.floor(Math.random() * 3) : 3 + Math.floor(Math.random() * 2)
  if (difficulty.value === 'hard') return Math.random() < 0.45 ? Math.floor(Math.random() * 4) : 2 + Math.floor(Math.random() * 5)
  return Math.random() < 0.72 ? Math.floor(Math.random() * 5) : Math.floor(Math.random() * 7)
}

function setDifficulty(level) {
  if (difficulty.value === level) return
  difficulty.value = level
}

function chooseFruit() {
  current.value = next.value
  next.value = randomFruit()
}

function resizeCanvas() {
  if (!stage.value || !canvas.value) return
  const bounds = stage.value.getBoundingClientRect()
  const pixelRatio = Math.min(window.devicePixelRatio || 1, 2)
  width = bounds.width
  height = bounds.height
  canvas.value.width = width * pixelRatio
  canvas.value.height = height * pixelRatio
  context = canvas.value.getContext('2d')
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0)
  if (!aim.value) aim.value = width / 2
  draw()
}

function addFruit(x, y, level, vx = 0, vy = 0) {
  items.push({ x, y, vx, vy, level, radius: fruits[level].radius, dead: false })
}

function dropFruit() {
  if (!gameStarted.value || gameOver.value || paused.value) return
  const fruit = fruits[current.value]
  const x = Math.max(fruit.radius + 8, Math.min(width - fruit.radius - 8, aim.value))
  const blocked = items.some(item => Math.abs(item.x - x) < item.radius + fruit.radius - 3 && item.y < 70 && item.y > 25)
  if (blocked) return
  addFruit(x, 42, current.value)
  holdUsed.value = false
  chooseFruit()
  saveActiveRound(true)
}

function holdCurrentFruit() {
  if (!gameStarted.value || gameOver.value || paused.value || holdUsed.value) return
  if (heldFruit.value === null) {
    heldFruit.value = current.value
    current.value = next.value
    next.value = randomFruit()
  } else {
    const swap = heldFruit.value
    heldFruit.value = current.value
    current.value = swap
  }
  holdUsed.value = true
  saveActiveRound(true)
}

function togglePause() {
  if (!gameStarted.value || gameOver.value) return
  paused.value = !paused.value
}

function getPointerX(event) {
  return event.clientX - canvas.value.getBoundingClientRect().left
}

function onPointerDown(event) {
  if (!gameStarted.value || gameOver.value) return
  pointerActive = true
  dragging.value = true
  aim.value = getPointerX(event)
  canvas.value.setPointerCapture(event.pointerId)
}

function onPointerMove(event) {
  if (pointerActive) aim.value = getPointerX(event)
}

function onPointerUp(event) {
  if (!pointerActive) return
  aim.value = getPointerX(event)
  pointerActive = false
  dragging.value = false
  if (selectedPowerup.value) usePowerupAt(event)
  else dropFruit()
}

function savePowerups() {
  localStorage.setItem('fruit-bump-powerups', JSON.stringify(powerupCounts.value))
}

function choosePowerup(id) {
  if (!gameStarted.value || gameOver.value || paused.value || powerupCounts.value[id] <= 0) return
  if (id === 'freeze') {
    powerupCounts.value.freeze -= 1
    freezeLeft.value = 5000
    selectedPowerup.value = null
    powerupMessage.value = '冰冻生效 5 秒'
    savePowerups()
    return
  }
  selectedPowerup.value = selectedPowerup.value === id ? null : id
  powerupMessage.value = selectedPowerup.value ? `点选要${id === 'hammer' ? '敲掉' : '炸开'}的位置` : ''
}

function usePowerupAt(event) {
  const kind = selectedPowerup.value
  const bounds = canvas.value.getBoundingClientRect()
  const x = event.clientX - bounds.left
  const y = event.clientY - bounds.top
  let changed = false
  if (kind === 'hammer') {
    let closest = -1
    let nearestDistance = 74
    items.forEach((item, index) => {
      const distance = Math.hypot(item.x - x, item.y - y)
      if (distance < nearestDistance) { nearestDistance = distance; closest = index }
    })
    if (closest >= 0) { items.splice(closest, 1); changed = true }
  } else if (kind === 'bomb') {
    const before = items.length
    items = items.filter(item => Math.hypot(item.x - x, item.y - y) > 92)
    changed = items.length < before
  }
  if (changed) {
    powerupCounts.value[kind] -= 1
    savePowerups()
    powerupMessage.value = kind === 'hammer' ? '敲掉了一个水果' : '炸弹清出了空间'
    saveActiveRound(true)
  } else {
    powerupMessage.value = '这里没有可以清除的水果'
  }
  selectedPowerup.value = null
  clearTimeout(powerupMessageTimer)
  powerupMessageTimer = setTimeout(() => { powerupMessage.value = '' }, 1500)
}

function demoRefillPowerups() {
  for (const item of powerupDefinitions) powerupCounts.value[item.id] += item.starting
  savePowerups()
  powerupMessage.value = '演示库存已补充'
  clearTimeout(powerupMessageTimer)
  powerupMessageTimer = setTimeout(() => { powerupMessage.value = '' }, 1500)
}

function activityClaimed(activity) {
  const claim = activityClaims.value[activity.id]
  if (activity.mode === 'once') return Boolean(claim)
  return claim === new Date().toISOString().slice(0, 10)
}

function isActivityClaimed(activity) { return activityClaimed(activity) }

function claimActivity(activity) {
  if (activityClaimed(activity)) return
  powerupCounts.value[activity.item] += activity.quantity
  activityClaims.value[activity.id] = activity.mode === 'daily' ? new Date().toISOString().slice(0, 10) : true
  savePowerups()
  localStorage.setItem('fruit-bump-activity-claims', JSON.stringify(activityClaims.value))
  powerupMessage.value = `已领取 ${activity.quantity} 个${powerupDefinitions.find(item => item.id === activity.item).name}`
  clearTimeout(powerupMessageTimer)
  powerupMessageTimer = setTimeout(() => { powerupMessage.value = '' }, 1500)
}

function activityPowerupName(activity) {
  return powerupDefinitions.find(item => item.id === activity.item)?.name || activity.item
}

function merge(a, b) {
  const level = a.level + 1
  a.dead = true
  b.dead = true
  addFruit((a.x + b.x) / 2, (a.y + b.y) / 2, level, (Math.random() - 0.5) * 0.8, -1.5)
  const now = performance.now()
  if (now - lastMergeTime < 2200) combo.value += 1
  else combo.value = 1
  lastMergeTime = now
  comboRemaining = 2200
  score.value += fruits[level].points * Math.min(combo.value, 5)
  if (score.value > bestScore.value) {
    bestScore.value = score.value
    localStorage.setItem('fruit-bump-best', String(score.value))
  }
  const colors = ['#fff2b0', '#ff986f', '#a786e8', '#84ca74']
  for (let i = 0; i < 10; i++) {
    const angle = Math.random() * Math.PI * 2
    const speed = 1 + Math.random() * 2.4
    particles.push({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, life: 24 + Math.random() * 12, color: colors[i % colors.length] })
  }
}

function updatePhysics(delta) {
  if (freezeLeft.value > 0) {
    freezeLeft.value = Math.max(0, freezeLeft.value - delta)
    return
  }
  const step = Math.min(delta / 16.67, 2)
  comboRemaining = Math.max(0, comboRemaining - delta)
  if (comboRemaining === 0) combo.value = 0
  particles = particles.filter(particle => particle.life > 0)
  for (const particle of particles) {
    particle.x += particle.vx * step
    particle.y += particle.vy * step
    particle.vy += 0.08 * step
    particle.life -= step
  }
  for (const item of items) {
    if (item.dead) continue
    item.vy += difficultyConfig.value.gravity * step
    item.x += item.vx * step
    item.y += item.vy * step
    item.vx *= 0.997
    if (item.x < item.radius + 8) {
      item.x = item.radius + 8
      item.vx = Math.abs(item.vx) * 0.3
    }
    if (item.x > width - item.radius - 8) {
      item.x = width - item.radius - 8
      item.vx = -Math.abs(item.vx) * 0.3
    }
    if (item.y > height - item.radius - 8) {
      item.y = height - item.radius - 8
      item.vy *= -0.18
      if (Math.abs(item.vy) < 0.8) item.vy = 0
    }
  }

  for (let pass = 0; pass < 3; pass++) {
    for (let i = 0; i < items.length; i++) {
      const a = items[i]
      if (a.dead) continue
      for (let j = i + 1; j < items.length; j++) {
        const b = items[j]
        if (b.dead) continue
        const dx = b.x - a.x
        const dy = b.y - a.y
        const distance = Math.hypot(dx, dy) || 0.01
        const minimum = a.radius + b.radius
        if (distance >= minimum) continue
        if (a.level === b.level && a.level < fruits.length - 1) {
          merge(a, b)
          break
        }
        const push = (minimum - distance) / 2
        const nx = dx / distance
        const ny = dy / distance
        a.x -= nx * push * 0.52
        a.y -= ny * push * 0.52
        b.x += nx * push * 0.52
        b.y += ny * push * 0.52
        const relative = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
        if (relative > 0) {
          a.vx -= nx * relative * 0.45
          a.vy -= ny * relative * 0.45
          b.vx += nx * relative * 0.45
          b.vy += ny * relative * 0.45
        }
      }
    }
  }

  items = items.filter(item => !item.dead)
  const dangerLine = height * difficultyConfig.value.dangerRatio
  if (items.some(item => item.y - item.radius < dangerLine && item.y > dangerLine + 22 && Math.abs(item.vy) < 1.1)) {
    gameOver.value = true
  }
}

function drawFruit(x, y, radius, emoji, ghost = false) {
  context.save()
  if (ghost) context.globalAlpha = 0.78
  context.shadowColor = '#68412633'
  context.shadowBlur = 5
  context.shadowOffsetY = 3
  context.fillStyle = '#fff4d4'
  context.beginPath()
  context.arc(x, y, radius, 0, Math.PI * 2)
  context.fill()
  context.shadowColor = 'transparent'
  context.font = `${radius * 1.48}px "Apple Color Emoji", "Segoe UI Emoji", sans-serif`
  context.textAlign = 'center'
  context.textBaseline = 'middle'
  context.fillText(emoji, x, y + 1)
  context.restore()
}

function draw() {
  if (!context) return
  context.clearRect(0, 0, width, height)
  context.save()
  context.strokeStyle = 'rgba(184, 139, 82, 0.15)'
  context.lineWidth = 1
  context.beginPath()
  for (let x = 16; x < width; x += 32) {
    context.moveTo(x, 12)
    context.lineTo(x, height - 12)
  }
  for (let y = 16; y < height; y += 32) {
    context.moveTo(12, y)
    context.lineTo(width - 12, y)
  }
  context.stroke()
  context.restore()

  if (!gameOver.value) {
    const fruit = fruits[current.value]
    const x = Math.max(fruit.radius + 8, Math.min(width - fruit.radius - 8, aim.value))
    context.save()
    context.globalAlpha = 0.45
    context.strokeStyle = '#ab7953'
    context.setLineDash([4, 5])
    context.beginPath()
    context.moveTo(x, 48)
    context.lineTo(x, height - 10)
    context.stroke()
    context.restore()
    drawFruit(x, 42, fruit.radius, fruit.emoji, true)
  }

  for (const item of items) {
    if (!item.dead) drawFruit(item.x, item.y, item.radius, fruits[item.level].emoji)
  }
  for (const particle of particles) {
    context.save()
    context.globalAlpha = Math.max(0, particle.life / 30)
    context.fillStyle = particle.color
    context.beginPath()
    context.arc(particle.x, particle.y, 3.5, 0, Math.PI * 2)
    context.fill()
    context.restore()
  }
}

function frame(time) {
  if (paused.value) {
    saveActiveRound()
    draw()
    animationId = requestAnimationFrame(frame)
    return
  }
  if (gameOver.value) {
    localStorage.removeItem(activeRoundStorageKey)
    draw()
    return
  }
  const delta = previousTime ? time - previousTime : 16.67
  previousTime = time
  updatePhysics(delta)
  draw()
  saveActiveRound()
  animationId = requestAnimationFrame(frame)
}

function saveActiveRound(force = false) {
  if (gameOver.value) {
    localStorage.removeItem(activeRoundStorageKey)
    return
  }
  if (!gameStarted.value) return
  const now = Date.now()
  if (!force && now - lastActiveRoundSaveAt < 1000) return
  const snapshot = {
    started: true,
    practice: practiceRound.value,
    difficulty: difficulty.value,
    score: score.value,
    current: current.value,
    next: next.value,
    items,
    heldFruit: heldFruit.value,
    holdUsed: holdUsed.value,
    paused: paused.value,
    combo: combo.value,
    comboRemaining,
    freezeLeft: freezeLeft.value,
    aim: aim.value,
  }
  try {
    localStorage.setItem(activeRoundStorageKey, JSON.stringify(snapshot))
    lastActiveRoundSaveAt = now
  } catch {}
}

function restoreActiveRound() {
  try {
    const snapshot = JSON.parse(localStorage.getItem(activeRoundStorageKey) || 'null')
    if (!snapshot?.started || !Array.isArray(snapshot.items)) return false
    if (snapshot.difficulty in difficultySettings) difficulty.value = snapshot.difficulty
    items = snapshot.items
    particles = []
    score.value = Number(snapshot.score) || 0
    current.value = Number(snapshot.current) || 0
    next.value = Number(snapshot.next) || 0
    heldFruit.value = snapshot.heldFruit ?? null
    holdUsed.value = Boolean(snapshot.holdUsed)
    paused.value = Boolean(snapshot.paused)
    combo.value = Number(snapshot.combo) || 0
    comboRemaining = Number(snapshot.comboRemaining) || 0
    freezeLeft.value = Number(snapshot.freezeLeft) || 0
    aim.value = Number(snapshot.aim) || width / 2
    gameStarted.value = true
    practiceRound.value = Boolean(snapshot.practice)
    gameOver.value = false
    gameOverReason.value = ''
    previousTime = 0
    lastActiveRoundSaveAt = Date.now()
    animationId = requestAnimationFrame(frame)
    staminaNotice.value = '已恢复上一局，本次没有再次扣体力。'
    clearTimeout(staminaNoticeTimer)
    staminaNoticeTimer = window.setTimeout(() => { staminaNotice.value = '' }, 5000)
    return true
  } catch {
    localStorage.removeItem(activeRoundStorageKey)
    return false
  }
}

function startGame() { startRound(true, false) }

function startFreePractice() {
  if (practiceUsed.value) return
  practiceUsed.value = true
  localStorage.setItem('fruit-bump-practice-used', 'yes')
  startRound(false, true)
}

function startRound(chargeStamina, isPractice) {
  // Ignore a second start click while a paid round is already in progress.
  if (gameStarted.value && !gameOver.value) return
  cancelAnimationFrame(animationId)
  if (chargeStamina && stamina.value < staminaPerGame) {
    gameOver.value = true
    gameOverReason.value = '体力不足，等恢复或打开体力商店。'
    showStaminaStore.value = false
    return
  }
  if (chargeStamina) {
    stamina.value -= staminaPerGame
    persistStamina()
  }
  localStorage.removeItem(activeRoundStorageKey)
  gameStarted.value = true
  practiceRound.value = isPractice
  items = []
  particles = []
  score.value = 0
  gameOver.value = false
  gameOverReason.value = ''
  paused.value = false
  freezeLeft.value = 0
  selectedPowerup.value = null
  combo.value = 0
  comboRemaining = 0
  lastMergeTime = 0
  heldFruit.value = null
  holdUsed.value = false
  pointerActive = false
  dragging.value = false
  previousTime = 0
  next.value = randomFruit()
  chooseFruit()
  saveActiveRound(true)
  animationId = requestAnimationFrame(frame)
}

function persistStamina() {
  localStorage.setItem('fruit-bump-stamina', JSON.stringify({ value: stamina.value, updatedAt: staminaUpdatedAt.value }))
}

function refreshLocalStamina() {
  const hours = Math.max(0, Math.floor((Date.now() - staminaUpdatedAt.value) / 3600000))
  if (!hours) return
  const wasFull = stamina.value >= staminaMax
  stamina.value = Math.min(staminaMax, stamina.value + hours * staminaRegen)
  staminaUpdatedAt.value = stamina.value >= staminaMax ? Date.now() : staminaUpdatedAt.value + hours * 3600000
  persistStamina()
  if (!wasFull && stamina.value >= staminaMax) {
    staminaNotice.value = '体力已满，可以继续玩 10 局！'
    clearTimeout(staminaNoticeTimer)
    staminaNoticeTimer = window.setTimeout(() => { staminaNotice.value = '' }, 5000)
  }
}

function buyStaminaPreview(product) {
  const wasShortage = gameOverReason.value.startsWith('体力不足')
  stamina.value = Math.min(staminaMax, stamina.value + Number(product.stamina_amount))
  staminaUpdatedAt.value = Date.now()
  persistStamina()
  showStaminaStore.value = false
  if (wasShortage && stamina.value >= staminaPerGame) {
    gameOver.value = false
    gameOverReason.value = ''
    gameStarted.value = false
  }
}

function compensateAccidentalRefreshStart() {
  const key = 'fruit-bump-refresh-start-refund-v4'
  if (localStorage.getItem(key)) return
  localStorage.setItem(key, 'done')
  try {
    const saved = JSON.parse(localStorage.getItem('fruit-bump-stamina') || 'null')
    if (!saved) return
    // This browser demo charged on every refresh in earlier builds, so the exact
    // number of accidental deductions is unknown. Restore the local demo to full.
    const restored = staminaMax
    const updatedAt = Date.now()
    localStorage.setItem('fruit-bump-stamina', JSON.stringify({ value: restored, updatedAt }))
    stamina.value = restored
    staminaUpdatedAt.value = updatedAt
  } catch {}
}

function dismissTutorial() {
  showTutorial.value = false
  localStorage.setItem('fruit-bump-tutorial-seen', 'yes')
}

function returnToLobby() {
  cancelAnimationFrame(animationId)
  localStorage.removeItem(activeRoundStorageKey)
  gameStarted.value = false
  gameOver.value = false
  gameOverReason.value = ''
  paused.value = false
  items = []
  particles = []
  draw()
}

onMounted(() => {
  compensateAccidentalRefreshStart()
  refreshLocalStamina()
  fetch('http://localhost:8080/api/config')
    .then(response => response.ok ? response.json() : null)
    .then(data => { if (data?.stamina_products?.length) staminaProducts.value = data.stamina_products })
    .catch(() => {})
  resizeCanvas()
  restoreActiveRound()
  staminaTimer = window.setInterval(refreshLocalStamina, 60000)
  window.addEventListener('resize', resizeCanvas)
  window.addEventListener('beforeunload', saveActiveRound)
  document.addEventListener('visibilitychange', saveActiveRound)
})

onUnmounted(() => {
  cancelAnimationFrame(animationId)
  window.clearInterval(staminaTimer)
  clearTimeout(powerupMessageTimer)
  clearTimeout(staminaNoticeTimer)
  window.removeEventListener('resize', resizeCanvas)
  window.removeEventListener('beforeunload', saveActiveRound)
  document.removeEventListener('visibilitychange', saveActiveRound)
})
</script>

<template>
  <main class="shell">
    <header class="top">
      <div class="brand">
        <h1>🍊 果果碰碰乐</h1>
        <p>相同水果碰在一起，就会长大一圈！</p>
      </div>
      <div class="score-box" aria-live="polite">
        <small>本局得分</small>
        <strong>{{ score }}</strong>
        <span class="best-score">最高 {{ bestScore }}</span>
      </div>
    </header>

    <div v-if="staminaNotice" class="stamina-toast" role="status">{{ staminaNotice }}</div>

    <section class="stamina-panel" aria-label="体力">
      <div class="stamina-title"><b>体力</b><strong>{{ stamina }} / {{ staminaMax }}</strong><span>每小时恢复 {{ staminaRegen }} 点</span></div>
      <div class="stamina-track"><div class="stamina-fill" :style="{ width: `${staminaPercent}%` }"></div></div>
      <small :class="{ 'stamina-full-label': isStaminaFull }">{{ staminaStatus }} · 每局开始扣 {{ staminaPerGame }} 点，结束本局不再扣</small>
    </section>

    <div class="difficulty-picker" aria-label="选择游戏难度">
      <span class="difficulty-label">难度</span>
      <button
        v-for="option in difficultyOptions"
        :key="option.key"
        class="difficulty-option"
        :class="{ active: difficulty === option.key }"
        @click="setDifficulty(option.key)"
      >{{ option.name }}</button>
      <small>{{ difficultyConfig.description }}</small>
    </div>

    <div ref="stage" class="stage">
      <canvas
        ref="canvas"
        aria-label="水果合成游戏区域，按住并移动瞄准，松开投放"
        @pointerdown="onPointerDown"
        @pointermove="onPointerMove"
        @pointerup="onPointerUp"
        @pointercancel="onPointerUp"
      />
      <div class="danger-line" :style="{ top: `${difficultyConfig.dangerRatio * 100}%` }"><span>小心别堆太高</span></div>
      <div v-if="combo > 1 && !gameOver" class="combo-badge">{{ combo }} 连击！</div>
      <div v-if="showTutorial" class="overlay tutorial-overlay">
        <section class="result-card" role="dialog" aria-modal="true" aria-labelledby="tutorial-title">
          <h2 id="tutorial-title">新手玩法</h2>
          <p>按住并移动瞄准，松手投放水果。</p>
          <p>相同水果碰撞会合成更大的水果；别让水果堆过虚线。</p>
          <p>正式局开始扣 10 点体力；可以先免费练习一局。</p>
          <button @click="dismissTutorial">知道了</button>
        </section>
      </div>
      <div v-if="!showTutorial && !gameStarted && !gameOver" class="overlay start-overlay">
        <section class="result-card" role="dialog" aria-modal="true" aria-labelledby="start-title">
          <h2 id="start-title">{{ stamina >= staminaPerGame ? '准备好了吗？' : '体力不足' }}</h2>
          <p>{{ stamina >= staminaPerGame ? `开始一局消耗 ${staminaPerGame} 点体力` : `还差 ${staminaPerGame - stamina} 点体力才能开始` }}</p>
          <p class="record-note">当前体力 {{ stamina }} / {{ staminaMax }}</p>
          <button :disabled="stamina < staminaPerGame" @click="startGame">开始游戏</button>
          <button v-if="!practiceUsed" class="secondary-button" @click="startFreePractice">免费练习一局（不扣体力）</button>
          <button v-if="stamina < staminaPerGame" class="secondary-button" @click="showStaminaStore = true">补充体力</button>
        </section>
      </div>
      <div v-if="gameOver" class="overlay">
        <section class="result-card" role="dialog" aria-modal="true" aria-labelledby="result-title">
          <h2 id="result-title">{{ gameOverReason || '果篮满啦！' }}</h2>
          <p v-if="!gameOverReason" class="record-note">水果堆到了警戒线，本局结束。{{ practiceRound ? '这是免费练习局。' : '本局已扣过体力，结束不会再扣；重新开局会再扣 10 点。' }}</p>
          <p>本局得分 <b>{{ finalScore }}</b></p>
          <p class="record-note">历史最高 {{ bestScore }}</p>
          <div class="result-actions">
            <button v-if="!gameOverReason" @click="startGame">再玩一局（消耗 {{ staminaPerGame }} 体力）</button>
            <button v-if="!gameOverReason" class="secondary-button" @click="returnToLobby">回到准备界面</button>
            <button class="secondary-button" @click="showStaminaStore = true">打开体力商店</button>
          </div>
        </section>
      </div>
      <div v-else-if="paused" class="overlay pause-overlay">
        <section class="result-card" role="dialog" aria-modal="true" aria-labelledby="pause-title">
          <h2 id="pause-title">休息一下</h2>
          <p>水果们正在等你回来</p>
          <button @click="togglePause">继续游戏</button>
        </section>
      </div>
    </div>

    <div class="controls">
      <div class="fruit-queue">
        <div class="next-fruit">下一个 <span>{{ fruits[next].emoji }}</span></div>
        <button class="hold-button" :disabled="holdUsed || paused || gameOver" @click="holdCurrentFruit">
          暂存 {{ heldFruit === null ? '—' : fruits[heldFruit].emoji }}
        </button>
      </div>
      <div class="button-row">
        <button class="secondary-button" :disabled="!gameStarted || gameOver" @click="togglePause">{{ paused ? '继续' : '暂停' }}</button>
        <button :disabled="!gameOver" @click="startGame">再开一局 · {{ staminaPerGame }} 体力</button>
      </div>
    </div>
    <section class="powerup-panel">
      <div class="powerup-heading"><b>道具</b><div class="powerup-actions"><button class="refill-button" @click="showActivities = true">🎁 活动 {{ availableActivityCount }}</button><button class="refill-button" @click="demoRefillPowerups">演示补充</button></div></div>
      <div class="powerup-list">
        <button
          v-for="item in powerupDefinitions"
          :key="item.id"
          class="powerup-button"
          :class="{ selected: selectedPowerup === item.id }"
          :disabled="powerupCounts[item.id] < 1 || !gameStarted || gameOver || paused"
          @click="choosePowerup(item.id)"
        ><span class="powerup-emoji">{{ item.emoji }}</span><span>{{ item.name }}</span><b>×{{ powerupCounts[item.id] }}</b></button>
      </div>
      <p class="powerup-hint">{{ powerupMessage || '锤子和炸弹选中后点击目标，冰冻立即生效。' }}</p>
      <div v-if="freezeLeft > 0" class="freeze-track"><div class="freeze-fill" :style="{ width: `${freezePercent}%` }"></div></div>
    </section>
    <p class="hint">按住并移动来瞄准，松开投放。满体力可连续玩 10 把，购买补充后可继续玩。</p>
    <div v-if="showStaminaStore" class="overlay store-overlay">
      <section class="result-card store-card" role="dialog" aria-modal="true" aria-labelledby="store-title">
        <h2 id="store-title">体力商店</h2>
        <p>体力上限 {{ staminaMax }}，当前 {{ stamina }}。演示页面补充不会扣款。</p>
        <div v-for="product in staminaProducts" :key="product.id || product.title" class="store-product">
          <span><b>{{ product.title }}</b><small>+{{ product.stamina_amount }} 体力 · ¥{{ (product.price_fen / 100).toFixed(2) }}</small></span>
          <button @click="buyStaminaPreview(product)">演示补充</button>
        </div>
        <button class="secondary-button" @click="showStaminaStore = false">关闭</button>
      </section>
    </div>
    <div v-if="showActivities" class="overlay activities-overlay">
      <section class="result-card activities-card" role="dialog" aria-modal="true" aria-labelledby="activities-title">
        <h2 id="activities-title">活动福利</h2>
        <p>领取的道具会加到本机试玩库存。</p>
        <article v-for="activity in activities" :key="activity.id" class="activity-card">
          <div><b>{{ activity.title }}</b><small>{{ activity.description }}</small><small>奖励 {{ activityPowerupName(activity) }} × {{ activity.quantity }} · {{ activity.mode === 'daily' ? '每天一次' : '每人一次' }}</small></div>
          <button :disabled="activityClaimed(activity)" @click="claimActivity(activity)">{{ activityClaimed(activity) ? '已领取' : '领取' }}</button>
        </article>
        <button class="secondary-button" @click="showActivities = false">关闭</button>
      </section>
    </div>
  </main>
</template>
