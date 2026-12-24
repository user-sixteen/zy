<script setup>
/** 登录页：品牌叙事、演示账号切换与 JWT 登录表单。 */
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowRight,
  Cpu,
  Eye,
  EyeOff,
  FileText,
  LockKeyhole,
  Search,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-vue-next'

import BrandMark from '../components/BrandMark.vue'
import { useToast } from '../composables/useToast'
import { authStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const { notify } = useToast()

const form = reactive({ username: 'admin', password: '123456' })
const showPassword = ref(false)
const submitting = ref(false)
const errorMessage = ref('')

const demos = [
  { role: '管理员', username: 'admin', hint: '统计 · 文档管理 · 问答' },
  { role: '普通用户', username: 'user', hint: '知识检索 · 智能问答' },
]

/** 填入演示账号并清除上一次的错误信息。 */
function chooseDemo(username) {
  form.username = username
  form.password = '123456'
  errorMessage.value = ''
}

/** 校验表单并登录，成功后按角色进入默认首页或原目标页面。 */
async function handleSubmit() {
  errorMessage.value = ''
  if (!form.username.trim() || !form.password) {
    errorMessage.value = '请输入用户名和密码'
    return
  }
  submitting.value = true
  try {
    const user = await authStore.login({ username: form.username.trim(), password: form.password })
    notify(`欢迎回来，${user.display_name}`, 'success')
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
    const fallback = user.role === 'admin' ? { name: 'admin-dashboard' } : { name: 'chat' }
    await router.replace(redirect || fallback)
  } catch (error) {
    errorMessage.value = error.message || '登录失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <section class="login-hero">
      <div class="hero-grid" aria-hidden="true" />
      <div class="orbit orbit-one" aria-hidden="true" />
      <div class="orbit orbit-two" aria-hidden="true" />

      <div class="hero-brand">
        <BrandMark :size="43" />
        <div><strong>知屿</strong><span>ZHĪYǓ · ENTERPRISE KNOWLEDGE</span></div>
      </div>

      <div class="hero-copy">
        <p class="hero-kicker"><Sparkles :size="14" /> 基于 LangChain 的企业级 RAG 助手</p>
        <h1>让企业知识，<br /><em>随问随到。</em></h1>
        <p class="hero-desc">把散落在制度、手册与规范里的经验，变成每位员工都能随时请教的可靠答案。每一次回答，都有据可循。</p>

        <div class="hero-features">
          <div><span><Search :size="17" /></span><p><strong>精准检索</strong><small>Chroma 向量召回</small></p></div>
          <div><span><Cpu :size="17" /></span><p><strong>本地推理</strong><small>Ollama · Qwen3</small></p></div>
          <div><span><ShieldCheck :size="17" /></span><p><strong>权限清晰</strong><small>角色分级管理</small></p></div>
        </div>
      </div>

      <div class="hero-demo" aria-hidden="true">
        <div class="demo-top"><span class="demo-mark"><Sparkles :size="14" /></span><span>知识库助手</span><i><b /> 已连接企业知识</i></div>
        <div class="demo-question">新员工入职第一周需要完成哪些事项？</div>
        <div class="demo-answer">
          <p>根据《新员工入职指引》，你可以按这四个步骤完成入职准备：</p>
          <ul>
            <li><span>01</span>激活企业邮箱与 OA 账号</li>
            <li><span>02</span>领取办公设备并确认直属导师</li>
            <li><span>03</span>完成信息安全与合规培训</li>
          </ul>
          <div class="demo-source"><FileText :size="14" /> 引用自《新员工入职指引》<span>匹配度 91%</span></div>
        </div>
        <div class="float-tag tag-a"><span><Search :size="14" /></span> 已召回 4 个相关片段</div>
        <div class="float-tag tag-b"><span><ShieldCheck :size="14" /></span> 回答有据可查</div>
      </div>

      <p class="hero-foot">企业内部知识库问答系统 <span>·</span> 数据与推理留在你的内网</p>
    </section>

    <section class="login-panel">
      <div class="login-box">
        <div class="mobile-brand"><BrandMark :size="38" /><strong>知屿</strong><span>企业知识库</span></div>
        <p class="login-eyebrow">WELCOME BACK</p>
        <h2>登录你的知识空间</h2>
        <p class="login-lead">使用企业账号登录，开始高效查找与提问。</p>

        <form class="login-form" novalidate @submit.prevent="handleSubmit">
          <label for="username">用户名</label>
          <div class="input-shell" :class="{ invalid: errorMessage }">
            <UserRound :size="18" />
            <input id="username" v-model="form.username" name="username" type="text" autocomplete="username" maxlength="50" placeholder="请输入用户名" @input="errorMessage = ''" />
          </div>

          <label for="password">密码</label>
          <div class="input-shell" :class="{ invalid: errorMessage }">
            <LockKeyhole :size="18" />
            <input id="password" v-model="form.password" name="password" :type="showPassword ? 'text' : 'password'" autocomplete="current-password" maxlength="128" placeholder="请输入密码" @input="errorMessage = ''" />
            <button class="eye-btn" type="button" :aria-label="showPassword ? '隐藏密码' : '显示密码'" @click="showPassword = !showPassword"><component :is="showPassword ? EyeOff : Eye" :size="18" /></button>
          </div>

          <div class="form-message" :class="{ visible: errorMessage }" role="alert">{{ errorMessage || ' ' }}</div>

          <button class="btn btn-primary btn-lg btn-block submit-btn" type="submit" :disabled="submitting">
            <span v-if="submitting" class="spinner" />
            {{ submitting ? '正在验证身份…' : '进入知识空间' }}
            <ArrowRight v-if="!submitting" :size="18" />
          </button>
        </form>

        <div class="demo-divider"><span>演示账号 · 点击快速填入</span></div>
        <div class="demo-accounts">
          <button v-for="demo in demos" :key="demo.username" type="button" class="demo-account" :class="{ selected: form.username === demo.username }" @click="chooseDemo(demo.username)">
            <span class="demo-role-icon"><ShieldCheck v-if="demo.username === 'admin'" :size="18" /><UserRound v-else :size="18" /></span>
            <span class="demo-role-text"><strong>{{ demo.role }} <code>{{ demo.username }}</code></strong><small>{{ demo.hint }}</small></span>
            <span class="demo-radio" />
          </button>
        </div>
        <p class="demo-password"><LockKeyhole :size="13" /> 演示账号初始密码均为 <code>123456</code></p>

        <p class="login-copyright">© 2026 知屿 · 企业内部知识库问答系统</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login-page { display: grid; min-height: 100vh; grid-template-columns: minmax(0, 1.08fr) minmax(440px, 0.92fr); background: #f7f9f6; }
.login-hero { position: relative; display: flex; flex-direction: column; min-height: 100vh; padding: 42px clamp(42px, 5.2vw, 82px) 32px; overflow: hidden; color: #eef8f4; background: #0d2523; }
.hero-grid { position: absolute; inset: 0; opacity: 0.16; background-image: linear-gradient(rgba(208, 236, 225, 0.14) 1px, transparent 1px), linear-gradient(90deg, rgba(208, 236, 225, 0.14) 1px, transparent 1px); background-size: 56px 56px; mask-image: linear-gradient(to bottom right, black, transparent 76%); }
.login-hero::before { position: absolute; top: -18%; right: -15%; width: 68%; aspect-ratio: 1; border-radius: 50%; background: radial-gradient(circle at 38% 40%, rgba(85, 195, 167, 0.3), rgba(31, 115, 99, 0.06) 48%, transparent 70%); content: ''; filter: blur(4px); }
.login-hero::after { position: absolute; bottom: -34%; left: -16%; width: 68%; aspect-ratio: 1; border-radius: 50%; background: radial-gradient(circle, rgba(188, 222, 131, 0.11), transparent 68%); content: ''; }
.orbit { position: absolute; border: 1px solid rgba(217, 239, 194, 0.1); border-radius: 50%; pointer-events: none; }
.orbit-one { top: 3%; right: -17%; width: 47vw; height: 47vw; }
.orbit-two { top: 9%; right: -9%; width: 37vw; height: 37vw; border-style: dashed; animation: orbit-spin 80s linear infinite; }
@keyframes orbit-spin { to { transform: rotate(360deg); } }
.hero-brand { position: relative; z-index: 2; display: flex; align-items: center; gap: 13px; }
.hero-brand strong { display: block; font-family: var(--font-display); font-size: 25px; line-height: 1.1; letter-spacing: 0.08em; }
.hero-brand span { display: block; margin-top: 5px; color: #8ba9a0; font-size: 9px; font-weight: 600; letter-spacing: 0.18em; }
.hero-copy { position: relative; z-index: 2; margin-top: clamp(56px, 10vh, 110px); max-width: 620px; }
.hero-kicker { display: inline-flex; align-items: center; gap: 7px; margin: 0 0 21px; padding: 7px 12px; color: #c8e9dd; border: 1px solid rgba(166, 223, 204, 0.17); border-radius: 100px; background: rgba(146, 216, 193, 0.07); font-size: 12px; font-weight: 550; letter-spacing: 0.025em; }
.hero-copy h1 { margin: 0; font-family: var(--font-display); font-size: clamp(43px, 4.9vw, 70px); font-weight: 700; line-height: 1.23; letter-spacing: -0.02em; }
.hero-copy h1 em { color: transparent; background: linear-gradient(100deg, #e7f2c2 10%, #83d8c0 92%); background-clip: text; -webkit-background-clip: text; font-style: normal; }
.hero-desc { max-width: 510px; margin: 25px 0 0; color: #9fbab1; font-size: 15px; line-height: 1.9; }
.hero-features { display: flex; flex-wrap: wrap; gap: 13px 29px; margin-top: 31px; }
.hero-features > div { display: flex; align-items: center; gap: 10px; }
.hero-features > div > span { display: grid; width: 36px; height: 36px; place-items: center; color: #b9e6d6; border: 1px solid rgba(173, 227, 208, 0.13); border-radius: 11px; background: rgba(255, 255, 255, 0.045); }
.hero-features p { margin: 0; }
.hero-features strong { display: block; color: #e4f1ec; font-size: 12.5px; font-weight: 600; }
.hero-features small { display: block; margin-top: 1px; color: #76968c; font-size: 10.5px; }
.hero-demo { position: relative; z-index: 2; width: min(100%, 500px); margin-top: clamp(35px, 6vh, 62px); padding: 18px 19px 17px; border: 1px solid rgba(226, 241, 235, 0.13); border-radius: 21px; background: linear-gradient(135deg, rgba(255, 255, 255, 0.09), rgba(255, 255, 255, 0.035)); box-shadow: 0 28px 60px rgba(1, 15, 13, 0.27); backdrop-filter: blur(16px); }
.demo-top { display: flex; align-items: center; gap: 8px; color: #dfeee8; font-size: 11.5px; font-weight: 600; }
.demo-mark { display: grid; width: 25px; height: 25px; place-items: center; color: var(--ink-950); border-radius: 8px; background: #bce8d6; }
.demo-top i { display: flex; align-items: center; gap: 5px; margin-left: auto; color: #9abbb0; font-size: 10px; font-style: normal; font-weight: 400; }
.demo-top b { width: 5px; height: 5px; border-radius: 50%; background: #8ed4a0; box-shadow: 0 0 0 3px rgba(142, 212, 160, 0.12); }
.demo-question { width: fit-content; max-width: 86%; margin: 14px 0 11px auto; padding: 9px 14px; color: #16322e; border-radius: 13px 13px 3px 13px; background: #c9ebdd; font-size: 12px; font-weight: 550; }
.demo-answer { padding: 2px 3px 0; color: #c0d5ce; font-size: 11.5px; line-height: 1.7; }
.demo-answer p { margin: 0 0 7px; }
.demo-answer ul { display: grid; gap: 5px; margin: 0; padding: 0; list-style: none; }
.demo-answer li { display: flex; align-items: center; gap: 8px; color: #dcebe5; }
.demo-answer li span { color: #89cdb9; font-family: "Cascadia Code", Consolas, monospace; font-size: 9px; }
.demo-source { display: flex; align-items: center; gap: 6px; margin-top: 12px; padding-top: 10px; color: #98b9ad; border-top: 1px solid rgba(222, 240, 232, 0.09); font-size: 10px; }
.demo-source span { margin-left: auto; color: #b5d989; }
.float-tag { position: absolute; display: flex; align-items: center; gap: 7px; padding: 9px 12px; color: #dcece5; border: 1px solid rgba(225, 242, 233, 0.14); border-radius: 12px; background: rgba(22, 54, 49, 0.87); box-shadow: 0 16px 30px rgba(3, 19, 16, 0.25); backdrop-filter: blur(15px); font-size: 10.5px; white-space: nowrap; }
.float-tag span { display: grid; width: 24px; height: 24px; place-items: center; color: #c6e8d9; border-radius: 7px; background: rgba(129, 214, 187, 0.13); }
.tag-a { top: 23px; right: -45px; }
.tag-b { right: -20px; bottom: 35px; }
.hero-foot { position: relative; z-index: 2; margin: auto 0 0; padding-top: 29px; color: #67887e; font-size: 11px; letter-spacing: 0.025em; }
.hero-foot span { margin: 0 6px; color: #9bbd82; }

.login-panel { display: grid; min-height: 100vh; padding: 36px clamp(28px, 6vw, 94px); place-items: center; background: radial-gradient(circle at 100% 0%, rgba(222, 243, 232, 0.68), transparent 36%), #f7f9f6; }
.login-box { width: 100%; max-width: 405px; }
.mobile-brand { display: none; }
.login-eyebrow { margin: 0 0 10px; color: var(--brand-700); font-size: 10.5px; font-weight: 750; letter-spacing: 0.2em; }
.login-box h2 { margin: 0; color: var(--ink-950); font-family: var(--font-display); font-size: clamp(29px, 2.6vw, 36px); line-height: 1.32; letter-spacing: -0.02em; }
.login-lead { margin: 11px 0 32px; color: var(--muted); font-size: 13.5px; }
.login-form label { display: block; margin: 0 0 8px 2px; color: var(--text-soft); font-size: 12.5px; font-weight: 650; }
.login-form label:not(:first-child) { margin-top: 18px; }
.input-shell { display: flex; align-items: center; gap: 10px; height: 50px; padding: 0 14px; color: #8ca09a; border: 1px solid #dce4de; border-radius: 13px; background: rgba(255, 255, 255, 0.88); box-shadow: 0 1px 2px rgba(18, 48, 45, 0.025); transition: 170ms ease; }
.input-shell:focus-within { color: var(--brand-700); border-color: var(--brand-500); box-shadow: 0 0 0 4px rgba(34, 165, 143, 0.1); background: #fff; }
.input-shell.invalid { border-color: #e5aaaa; }
.input-shell input { width: 100%; height: 100%; padding: 0; color: var(--ink-950); border: 0; outline: 0; background: transparent; font-size: 14px; }
.input-shell input::placeholder { color: #aab8b3; }
.input-shell input:-webkit-autofill { -webkit-text-fill-color: var(--ink-950); box-shadow: 0 0 0 100px #fff inset; }
.eye-btn { display: grid; width: 32px; height: 32px; flex: 0 0 32px; padding: 0; place-items: center; color: #8ca09a; border: 0; border-radius: 8px; background: transparent; }
.eye-btn:hover { color: var(--brand-700); background: var(--brand-50); }
.form-message { min-height: 31px; padding: 7px 2px 0; color: transparent; font-size: 12px; }
.form-message.visible { color: #c24e50; }
.submit-btn { margin-top: 1px; background: linear-gradient(112deg, #12302d, #155f54); box-shadow: 0 12px 24px rgba(18, 48, 45, 0.2); }
.submit-btn:hover:not(:disabled) { background: linear-gradient(112deg, #16433d, #117565); }
.spinner { width: 17px; height: 17px; border: 2px solid rgba(255, 255, 255, 0.34); border-top-color: #fff; border-radius: 50%; animation: spin 700ms linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.demo-divider { display: flex; align-items: center; gap: 13px; margin: 29px 0 14px; color: #99a8a3; font-size: 10.5px; white-space: nowrap; }
.demo-divider::before, .demo-divider::after { width: 100%; height: 1px; background: #e0e7e1; content: ''; }
.demo-accounts { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.demo-account { display: flex; align-items: center; gap: 9px; min-width: 0; padding: 11px 10px; text-align: left; color: var(--text-soft); border: 1px solid #e0e7e1; border-radius: 13px; background: rgba(255, 255, 255, 0.68); transition: 170ms ease; }
.demo-account:hover { border-color: #b7d7cd; background: #fff; transform: translateY(-1px); box-shadow: 0 7px 17px rgba(18, 48, 45, 0.055); }
.demo-account.selected { border-color: #9dcec0; background: #f5fbf9; box-shadow: 0 0 0 2px rgba(34, 165, 143, 0.07); }
.demo-role-icon { display: grid; width: 34px; height: 34px; flex: 0 0 34px; place-items: center; color: var(--brand-700); border-radius: 10px; background: var(--brand-100); }
.demo-account:nth-child(2) .demo-role-icon { color: #a06a2d; background: var(--amber-100); }
.demo-role-text { min-width: 0; flex: 1; }
.demo-role-text strong { display: block; color: var(--ink-900); font-size: 11.5px; font-weight: 650; white-space: nowrap; }
.demo-role-text code { margin-left: 2px; color: var(--muted); font-family: "Cascadia Code", Consolas, monospace; font-size: 10px; font-weight: 500; }
.demo-role-text small { display: block; margin-top: 2px; overflow: hidden; color: #8a9a94; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }
.demo-radio { width: 13px; height: 13px; flex: 0 0 13px; border: 1.5px solid #c4d1cb; border-radius: 50%; }
.demo-account.selected .demo-radio { border: 4px solid var(--brand-600); }
.demo-password { display: flex; align-items: center; justify-content: center; gap: 5px; margin: 14px 0 0; color: #879791; font-size: 10.5px; }
.demo-password code { color: var(--text-soft); font-family: "Cascadia Code", Consolas, monospace; font-weight: 650; }
.login-copyright { margin: 33px 0 0; color: #a1aea9; font-size: 10px; text-align: center; }

@media (max-height: 820px) and (min-width: 981px) {
  .hero-copy { margin-top: 44px; }
  .hero-demo { margin-top: 30px; }
  .hero-copy h1 { font-size: 50px; }
  .hero-features { margin-top: 23px; }
  .login-panel { padding-top: 24px; padding-bottom: 24px; }
  .login-lead { margin-bottom: 24px; }
  .login-copyright { margin-top: 20px; }
}

@media (max-width: 1100px) {
  .login-page { grid-template-columns: minmax(0, 0.9fr) minmax(420px, 1.1fr); }
  .hero-demo { transform: scale(0.93); transform-origin: left top; }
  .hero-features { gap: 12px 18px; }
  .tag-a { right: -5px; }
  .tag-b { right: 8px; }
}

@media (max-width: 860px) {
  .login-page { display: block; background: #f7f9f6; }
  .login-hero { min-height: auto; padding: 25px 26px 28px; }
  .hero-brand { display: none; }
  .hero-copy { margin-top: 0; }
  .hero-kicker { margin-bottom: 14px; }
  .hero-copy h1 { font-size: 37px; }
  .hero-copy h1 br { display: none; }
  .hero-desc { margin-top: 13px; font-size: 13px; line-height: 1.75; }
  .hero-features, .hero-demo, .hero-foot, .orbit { display: none; }
  .login-panel { min-height: auto; padding: 34px 24px 30px; place-items: start center; background: transparent; }
  .login-box { max-width: 430px; }
  .mobile-brand { display: flex; align-items: center; gap: 8px; margin-bottom: 29px; color: var(--ink-950); }
  .mobile-brand strong { font-family: var(--font-display); font-size: 20px; letter-spacing: 0.06em; }
  .mobile-brand span { margin-left: auto; color: var(--muted); font-size: 11px; letter-spacing: 0.08em; }
}

@media (max-width: 420px) {
  .demo-accounts { grid-template-columns: 1fr; }
  .login-hero { padding: 22px 20px 24px; }
  .hero-copy h1 { font-size: 32px; }
  .login-panel { padding: 29px 20px 26px; }
}
</style>

