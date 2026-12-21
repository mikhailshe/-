(() => {
  const canvas = document.getElementById("demand");
  if (!canvas || !window.Chart) return; // Таблица и итоги работают без JavaScript.
  const data = JSON.parse(document.getElementById("graph-data").textContent);
  const modes = document.querySelector(".modes");
  const names = {issued: "Билеты", sessions: "Сеансы"};
  const colors = {issued: "#007661", sessions: "#455fb1"};
  canvas.parentElement.hidden = false;
  modes.hidden = false;
  const labels = {
    id: "barValues",
    afterDatasetsDraw(chart) {
      const {ctx} = chart;
      ctx.save();
      ctx.fillStyle = "#122923";
      ctx.font = "600 13px Roboto, sans-serif";
      ctx.textBaseline = "middle";
      chart.getDatasetMeta(0).data.forEach((bar, i) => {
        ctx.fillText(chart.data.datasets[0].data[i], bar.x + 7, bar.y);
      });
      ctx.restore();
    }
  };
  const graph = new Chart(canvas, {
    type: "bar",
    data: {labels: data.labels, datasets: [{
      label: names.issued, data: data.issued, backgroundColor: colors.issued,
      borderRadius: 5, maxBarThickness: 18
    }]},
    options: {
      indexAxis: "y", responsive: true, maintainAspectRatio: false, animation: false,
      layout: {padding: {right: 38}},
      plugins: {legend: {display: false}},
      scales: {
        x: {beginAtZero: true, ticks: {precision: 0, maxTicksLimit: 6, color: "#4c625c"},
            border: {display: false}, grid: {color: "#e5efeb"}},
        y: {grid: {display: false}, border: {display: false},
            ticks: {autoSkip: false, color: "#122923", font: {family: "Roboto, sans-serif", size: 13}}}
      }
    },
    plugins: [labels]
  });
  modes.addEventListener("click", event => {
    const key = event.target.dataset.series;
    if (!Object.hasOwn(names, key)) return;
    modes.querySelectorAll("button").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.series === key));
    });
    document.getElementById("chart-title").textContent = key === "issued" ? "Спрос по категориям" : "Сеансы по категориям";
    canvas.setAttribute("aria-label", names[key] + " по категориям");
    Object.assign(graph.data.datasets[0], {data: data[key], label: names[key], backgroundColor: colors[key]});
    graph.update();
  });
})();
