window.WalsegSegmentDeck = {
  name: "WalsegSegmentDeck",
  props: {
    volumes: Array,
    segments: Array,
    selectedVol: String,
    board: { type: Object, default: null },
  },
  emits: ["select-vol", "budget-action"],
  computed: {
    breakerOpen() {
      return !!(this.board && this.board.budget && this.board.budget.breaker_open);
    },
  },
  template: `
  <section class="panel" data-page="segment-deck">
    <h2>段卷与段文件</h2>
    <p class="muted">512 字节页为最小寻址单位；正式段与混收段分开展示。walseg-14：预算计数、健康条与正式段卷三处同账。</p>
    <WalsegBudgetBar :board="board"></WalsegBudgetBar>
    <div class="form-row" style="margin-top:12px">
      <label>段卷
        <select :value="selectedVol" @change="$emit('select-vol', $event.target.value)" data-testid="volume-select">
          <option v-for="v in volumes" :key="v.vol_key" :value="v.vol_key">{{ v.vol_key }} · 分片 {{ v.shard_id }}</option>
        </select>
      </label>
      <button v-if="breakerOpen" class="btn btn-danger" data-testid="budget-expand-btn"
              @click="$emit('budget-action', { action: 'expand' })">扩容并复位熔断（值班核准）</button>
      <span v-if="breakerOpen" class="muted">甲路径不设溢流缓冲；须扩容/减载核准后由值班操作复位，策略始终为 hard_break。</span>
    </div>
    <table v-if="segments.length" data-testid="segment-table">
      <thead><tr><th>段号</th><th>epoch</th><th>页数</th><th>字节</th><th>状态</th><th>路径标签</th></tr></thead>
      <tbody>
        <tr v-for="s in segments" :key="s.seg_no" :data-formal-status="s.formal_status">
          <td>{{ s.seg_no }}</td><td>{{ s.epoch }}</td><td data-testid="segment-page-count">{{ s.page_count }}</td>
          <td>{{ s.byte_size }}</td>
          <td><span :class="s.formal_status === 'formal' ? 'tag-ok' : 'tag-warn'">{{ s.formal_status }}</span></td>
          <td>{{ s.path_label }}</td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">该卷尚无段文件，请先投喂字节。</p>
    <p class="muted">页宽固定 512 字节；段号与 epoch 列仅反映最近元数据，不代表回放已完成。</p>
    <p class="muted">混收段 formal_status 为 mixed 时，看板须与隔离廊条目数交叉核对；预算熔断后的超限页不会出现在本表。</p>
  </section>`
};
