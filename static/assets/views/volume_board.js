window.WalsegVolumeBoard = {
  name: "WalsegVolumeBoard",
  props: { cards: Array },
  methods: {
    quotaLabel(card) {
      if (card.budget) {
        const b = card.budget;
        return b.used_pages + " / " + b.quota_pages + " 页 (" + (b.utilization * 100).toFixed(0) + "%)";
      }
      if (!window.WalsegFormat) return card.used_pages + "/" + card.quota_pages;
      return window.WalsegFormat.formatQuota(card.used_pages, card.quota_pages);
    },
    healthOf(card) {
      if (card.budget) return card.budget.health || "green";
      const ratio = card.quota_pages ? card.used_pages / card.quota_pages : 0;
      if (ratio >= 1) return "red";
      if (ratio >= 0.85) return "amber";
      return "green";
    },
    stateClass(card) {
      return "text-" + this.healthOf(card);
    },
    stateText(card) {
      const h = this.healthOf(card);
      return h === "red" ? "红 · 熔断/满额" : h === "amber" ? "黄 · 接近红线" : "绿 · 正常";
    },
  },
  template: `
  <section class="panel" data-page="volume-board">
    <h2>段卷配额看板（全卷 · 与健康条同账）</h2>
    <div class="fault-grid">
      <div v-for="c in cards" :key="c.vol_key" class="fault-card volume-card"
           :class="'volume-card-' + healthOf(c)" :data-health="healthOf(c)"
           :data-testid="'volume-card-' + c.vol_key">
        <strong>{{ c.vol_key }}</strong>
        <div class="muted">分片 {{ c.shard_id }} · 卷状态 {{ c.status }} · 策略 {{ c.budget ? c.budget.policy : 'legacy' }}</div>
        <div :class="stateClass(c)" class="volume-quota-line" data-testid="card-quota">{{ quotaLabel(c) }} · {{ stateText(c) }}</div>
        <div class="budget-mini-track"><div class="budget-mini-fill" :class="'fill-' + healthOf(c)"
             :style="{ width: Math.max(0, Math.min(100, (c.quota_pages ? c.used_pages / c.quota_pages * 100 : 100))) + '%' }"></div></div>
        <div class="muted">正式页 {{ c.formal_pages || c.formal_page_estimate || 0 }} · 段 {{ c.segment_count }} · 隔离 {{ c.quarantine_rows }}</div>
        <div v-if="c.budget && c.budget.breaker_open" class="tag-bad">硬熔断中：超限页入口丢弃</div>
        <div class="muted">{{ c.note }}</div>
      </div>
    </div>
  </section>`,
};
