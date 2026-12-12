window.WalsegIngestLane = {
  name: "WalsegIngestLane",
  props: {
    volumes: Array,
    selectedVol: String,
    lastJob: Object,
    board: { type: Object, default: null },
  },
  emits: ["ingested", "rejected"],
  data() {
    return { sourceName: "", strictCrc: true, busy: false, message: "", messageKind: "" };
  },
  methods: {
    async submit(ev) {
      const file = this.$refs.file.files[0];
      if (!file) {
        this.message = "请选择段文件";
        this.messageKind = "bad";
        return;
      }
      const fd = new FormData();
      fd.append("vol_key", this.selectedVol);
      fd.append("source_name", this.sourceName || file.name);
      fd.append("strict_crc", this.strictCrc ? "true" : "false");
      fd.append("file", file);
      this.busy = true;
      this.message = "";
      this.messageKind = "";
      try {
        const res = await fetch("/api/ingest/upload", { method: "POST", body: fd, credentials: "include" });
        const data = await res.json();
        if (!data.ok) {
          // 甲路径硬熔断：入口拒绝，明确红条消息并通知父级刷新三处显示
          this.messageKind = "bad";
          this.message = (data.error_code ? "[" + data.error_code + "] " : "") + (data.message || "投喂失败");
          this.$emit("rejected", data);
          return;
        }
        const o = data.outcome || {};
        if (o.breaker_open || (o.discarded_pages || 0) > 0) {
          this.messageKind = "warn";
          this.message =
            "作业 " + o.job_key + "：好页 " + o.good_pages + " / 坏页 " + o.bad_pages +
            "；预算红线触发硬熔断，红线内准入 " + o.admitted_pages +
            " 页，超限入口丢弃 " + o.discarded_pages + " 页（未建缓冲草稿）。";
        } else {
          this.messageKind = "ok";
          this.message = "作业 " + o.job_key + " 完成 · 好页 " + o.good_pages + " / 坏页 " + o.bad_pages;
        }
        this.$emit("ingested", o);
      } catch (err) {
        this.messageKind = "bad";
        this.message = "投喂请求异常：" + err;
        this.$emit("rejected", null);
      } finally {
        this.busy = false;
      }
    },
  },
  template: `
  <section class="panel" data-page="ingest-lane">
    <h2>字节投喂</h2>
    <p class="muted">仅接受页长整数倍的原始段；CRC 严检开启时畸形页进入隔离廊。walseg-14：预算顶红瞬间入口硬熔断，超限页丢弃、正式段卷停增。</p>
    <WalsegBudgetBar :board="board" compact></WalsegBudgetBar>
    <div class="form-row" style="margin-top:12px">
      <label>源名<input v-model="sourceName" placeholder="如 ws-qtg-14-feed"/></label>
      <label>严检 CRC<input type="checkbox" v-model="strictCrc"/></label>
      <label>段文件<input type="file" ref="file" data-testid="ingest-file-input"/></label>
      <button class="btn" :disabled="busy" data-testid="ingest-submit-btn" @click="submit">开始投喂</button>
    </div>
    <p v-if="message" :class="messageKind === 'bad' ? 'tag-bad' : messageKind === 'warn' ? 'tag-warn' : 'tag-ok'"
       data-testid="ingest-message" role="alert">{{ message }}</p>
    <div v-if="lastJob" class="muted">最近：{{ lastJob.job_key }} · 好页 {{ lastJob.good_pages }} / 坏页 {{ lastJob.bad_pages }}</div>
    <ul class="muted" style="margin-top:10px;padding-left:18px">
      <li>段文件须为 512 字节整数倍，否则上传直接被拒。</li>
      <li>严检 CRC 开启时单页校验失败会记入隔离廊（红线内）。</li>
      <li>甲路径 hard_break：配额按入口页帧原子占用；顶红即锁存，超限来页全部丢弃且不建缓冲草稿。</li>
      <li>熔断后需值班在「段卷」页扩容并复位，策略不会在两种账法间摇摆。</li>
    </ul>
  </section>`
};
