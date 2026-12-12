const { createApp } = Vue;

const app = createApp({
  components: {
    WalsegSegmentDeck: window.WalsegSegmentDeck,
    WalsegIngestLane: window.WalsegIngestLane,
    WalsegJournalRail: window.WalsegJournalRail,
    WalsegDecodeBench: window.WalsegDecodeBench,
    WalsegVolumeBoard: window.WalsegVolumeBoard,
    WalsegQuarantineShelf: window.WalsegQuarantineShelf,
  },
  data() {
    return {
      view: "segments",
      profile: null,
      login: "walseg01",
      password: "walseg01",
      loginError: "",
      volumes: [],
      boards: [],
      selectedVol: "",
      segments: [],
      quarantine: [],
      journal: [],
      faults: [],
      lastJob: null,
      pollTimer: null,
    };
  },
  computed: {
    selectedBoard() {
      return this.boards.find((b) => b.vol_key === this.selectedVol) || null;
    },
    selectedHealth() {
      return (this.selectedBoard && this.selectedBoard.budget && this.selectedBoard.budget.health) || "green";
    },
  },
  async mounted() {
    await this.trySession();
    // 实验台验收常由外部脚本经 API 打洪峰后再看面板；2s 轮询保证三处显示自动同账。
    this.pollTimer = setInterval(() => {
      if (this.profile) this.refreshLive();
    }, 2000);
  },
  beforeUnmount() {
    if (this.pollTimer) clearInterval(this.pollTimer);
  },
  methods: {
    async trySession() {
      const res = await fetch("/api/auth/me", { credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        this.profile = data.profile;
        await this.bootstrap();
      }
    },
    async doLogin() {
      this.loginError = "";
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ login: this.login, password: this.password }),
      });
      const data = await res.json();
      if (!data.ok) { this.loginError = data.message || "登录失败"; return; }
      this.profile = data.profile;
      await this.bootstrap();
    },
    async bootstrap() {
      await Promise.all([this.loadVolumes(), this.loadBoards(), this.loadJournal(), this.loadFaults()]);
      if (this.volumes.length && !this.selectedVol) {
        this.selectedVol = this.volumes[0].vol_key;
      }
      await Promise.all([this.loadSegments(), this.loadQuarantine()]);
    },
    async refreshLive() {
      await Promise.all([this.loadBoards(), this.loadSegments(), this.loadQuarantine(), this.loadJournal()]);
    },
    async loadVolumes() {
      const res = await fetch("/api/volumes", { credentials: "include" });
      const data = await res.json();
      this.volumes = data.items || [];
    },
    async loadBoards() {
      try {
        const res = await fetch("/api/volumes/board", { credentials: "include" });
        const data = await res.json();
        this.boards = data.items || [];
      } catch (err) { /* 轮询偶发失败不炸面板 */ }
    },
    async loadSegments() {
      if (!this.selectedVol) return;
      const res = await fetch("/api/volumes/" + encodeURIComponent(this.selectedVol) + "/segments", { credentials: "include" });
      const data = await res.json();
      this.segments = data.items || [];
    },
    async loadQuarantine() {
      if (!this.selectedVol) return;
      try {
        const res = await fetch("/api/quarantine/" + encodeURIComponent(this.selectedVol), { credentials: "include" });
        const data = await res.json();
        this.quarantine = data.items || [];
      } catch (err) { this.quarantine = []; }
    },
    async loadJournal() {
      const res = await fetch("/api/journal/recent", { credentials: "include" });
      const data = await res.json();
      this.journal = data.items || [];
    },
    async loadFaults() {
      const res = await fetch("/api/slotbook/faults", { credentials: "include" });
      const data = await res.json();
      this.faults = data.items || [];
    },
    onSelectVol(key) {
      this.selectedVol = key;
      Promise.all([this.loadSegments(), this.loadQuarantine()]);
    },
    async onIngested(_outcome) {
      await this.refreshLive();
      this.loadVolumes();
    },
    async onRejected(_data) {
      await this.refreshLive();
      this.loadVolumes();
    },
    async onBudgetAction(payload) {
      if (!this.selectedVol) return;
      const board = this.selectedBoard;
      let quotaPages = null;
      if (payload && payload.action === "expand" && board) {
        // 扩容核准：在已占用之上增加 64 页，并确保新配额大于占用以复位绿态。
        quotaPages = Math.max(Number(board.quota_pages) || 0, Number(board.used_pages) || 0) + 64;
      }
      try {
        const res = await fetch("/api/volumes/" + encodeURIComponent(this.selectedVol) + "/budget/config", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({ action: (payload && payload.action) || "configure", quota_pages: quotaPages, detail: "值班面板扩容核准" }),
        });
        const data = await res.json();
        if (data.ok) {
          await this.refreshLive();
          this.loadVolumes();
        }
      } catch (err) { /* 按钮侧无额外报错通道，轮询会带回真实状态 */ }
    },
    setView(name) { this.view = name; },
  },
  template: `
  <div class="shell" v-if="profile">
    <header class="topbar">
      <div class="brand">WAL 段实验室 · {{ profile.display_name }}</div>
      <span v-if="selectedBoard" class="top-health" :data-health="selectedHealth"
            data-testid="topbar-health" :title="selectedBoard.budget ? selectedBoard.budget.health_label : ''"
            @click="setView('segments')">
        <i class="health-lamp" :class="'lamp-' + selectedHealth"></i>
        {{ selectedVol }} · 健康{{ selectedHealth === 'red' ? '红/熔断' : selectedHealth === 'amber' ? '黄/告警' : '绿/正常' }}
      </span>
      <nav class="nav">
        <button :class="{active: view==='segments'}" data-testid="nav-segments" @click="setView('segments')">段卷</button>
        <button :class="{active: view==='ingest'}" data-testid="nav-ingest" @click="setView('ingest')">投喂</button>
        <button :class="{active: view==='journal'}" data-testid="nav-journal" @click="setView('journal')">日志</button>
        <button :class="{active: view==='decode'}" data-testid="nav-decode" @click="setView('decode')">解码</button>
      </nav>
    </header>
    <main class="main">
      <template v-show="view==='segments'">
        <WalsegSegmentDeck :volumes="volumes" :segments="segments" :selected-vol="selectedVol"
          :board="selectedBoard" @select-vol="onSelectVol" @budget-action="onBudgetAction"/>
        <WalsegVolumeBoard :cards="boards"/>
        <WalsegQuarantineShelf :items="quarantine" :vol-key="selectedVol"/>
      </template>
      <WalsegIngestLane v-show="view==='ingest'" :volumes="volumes" :selected-vol="selectedVol"
        :last-job="lastJob" :board="selectedBoard" @ingested="onIngested" @rejected="onRejected"/>
      <WalsegJournalRail v-show="view==='journal'" :entries="journal"/>
      <WalsegDecodeBench v-show="view==='decode'" :faults="faults"/>
    </main>
  </div>
  <div v-else class="login-box panel" data-page="duty-login">
    <h2>值班登录</h2>
    <p class="muted">walseg-14 验收账号 walseg01 / walseg01</p>
    <input v-model="login" placeholder="账号" data-testid="login-input"/>
    <input v-model="password" type="password" placeholder="口令" data-testid="password-input" @keyup.enter="doLogin"/>
    <button data-testid="login-btn" @click="doLogin">进入实验室</button>
    <p class="tag-bad" v-if="loginError" data-testid="login-error">{{ loginError }}</p>
  </div>
  `,
});

// 嵌套视图模板中使用的共享健康条做全局注册，保证任意子组件都能解析。
app.component("WalsegBudgetBar", window.WalsegBudgetBar);
app.mount("#app");
