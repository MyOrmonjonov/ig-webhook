(function () {
  // AI javob berolmay qisqa raqamga yo'naltirgan suhbatlar sonini barcha
  // sahifalarda (Inbox, Bilim bazasi, AI, Operatorlar, Statistika) kuzatib,
  // "Inbox" yonidagi nishonni yangilaydi va yangi holat chiqqanda ovoz +
  // brauzer bildirishnomasi beradi.
  const BEEP =
    "data:audio/wav;base64,UklGRsQFAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YaAFAAB/vuHWo2AqHDp4ud/YqWYuHDZys9zarmwzHDNsrtrc" +
    "s3I3HTBmqNfduHg8Hi1hotPdvH5BICpbnNDewIVGIihWlszexIpLJCZRkMjdx5BRJyVMisPcy5ZWKiRHhL/bzZtcLSNDf7ra0KFi" +
    "MCM/ebXY0qZoNCM8c7DW1KttOCM4barT1a9zPCQ1aKXQ1rR5QSUzY6DN17h/RScwXprK17uESiguWZXG17+KTystVI/C1sKPVC0r" +
    "UIm+1sWUWTAqS4S61MiZXzMqSH+108qeZDYqRHmx0cyjaToqQXSsz82nbz0qPm+nzc6rdEErO2qiys+veUYsOGWdx9CzfkotNmCY" +
    "xNC3hE4vNFyTwdC6iVMxM1eOvc+9jlg0MlOJuc+/klw2MVCEtc7Cl2E5MUx+sczEnGY8MEl6rcrFoGs/MUZ1qMjHpHBDMUNwpMbI" +
    "qHVGMkBrn8TJq3pKMz5nmsHJr39ONDxjlr7JsoNSNjtfkbvJtYhXODlbjLjIt4xbOjhXiLTIupFfPDhUg7DHvJVkPzdQf6zFvplo" +
    "QjdNeqnEv51tRThLdqTCwKFxSDhIcaDAwaR2TDlGbZy9wqd6TzpEaZi7wqp+UztCZZS4wq2DVj1BYo+1wrCHWj5AXouywrKLXkA/" +
    "W4evwbSPYkM/WIOswLaTZkU+VX+ovriWakg+Unqkvbmab0s+UHahu7qdc00/TnOdubugd1FATG+Zt7uje1RBSmuVtbumfldCSWiR" +
    "sruogltDR2WOsLurhl5FRmGKrbutimJHRl+GqrqvjWVJRVyCp7mwkWlLRVl+pLixlG1ORVd7oLazl3BQRVV3nbWzmnRTRlN0mrO0" +
    "nXdWR1FxlrG0n3tZSFBtk6+1on5cSU9qj6y0pIJfSk5ojKq0poViTE1liKe0p4hlTUxihaWzqYxoT0xggqKyqo5rUUxefp+xq5Fv" +
    "U0xce5ywrJRyVkxaeJmurZd1WE1YdZasrZl4W05XcpOrrpt7XU5WcJCprp1+YFBVbY2nrp+BY1FUaoqkraGEZlJTaIeiraKHaFRT" +
    "ZoSgrKOKa1ZTZIGdq6SMbldTYn+bqqWPcVlTYHyYqaaRdFtTX3mWp6aTdl5UXneTpqeVeWBUXXSQpKeXfGJVXHKOo6eZfmRWW3CL" +
    "oaeagWdYWm2In6acg2lZWmuGnaadhmxaWmqDm6WeiG5cWWiBmaSfinFdWmd/lqOfjHNfWmV8lKKgjnVhWmR6kqGgkHhjW2N4kJ+g" +
    "kXplW2J2jZ6gk3xnXGF0i52glH5pXWFyiZuglYFrXmBwh5mfloNtX2BvhZefl4VvYWBtgpaemIZxYmBsgJSdmYhzZGBrf5KcmYp1" +
    "ZWFqfZCbmYt3Z2Fpe46amox5aGJoeYyZmo57amJoeIqYmY99bGNndomWmZB+bWRndYeVmZGAb2Vnc4WUmJGCcWZncoOSmJKDcmdn" +
    "cYKRl5KFdGhncICPlpOGdmpnb3+OlpOHd2tob32MlZOIeWxobnyKlJOJem5pbnqJk5OKfG9pbXmHkZOLfXBqbXiGkJKLfnJrbXeF" +
    "j5KMgHNsbXaDjpGMgXRtbXaCjZGNgnZubXWBjJCNg3dvbnSAipCNhHhwbnR+iY+NhXlxbnN9iI6NhXtyb3N9h42NhnxzcHN8hoyM" +
    "hn10cHN7hYuMh351cXN6g4qMh392cnN6gomLh393cnN5goiLh4B4c3R5gYeKh4F5dHR5gIaJh4F6dXR4f4aJh4J7dnV4f4WIh4J8" +
    "d3V4foSHh4J8d3Z4fYOGhoJ9eHd4fYKGhoN+eXd5fYKFhYN+enh5fIGEhYN+e3h5fICDhIJ/e3l6fICDhIJ/fHp6fH+Cg4J/fHt7" +
    "fH+BgoJ/fXt7fH+BgoF/fXx8fX6AgYF/fn18fX6AgIB/fn19fX5/gIB/fn59fn5/f39/fn5+fn5/f38=";

  function getAccountFilter() {
    try { return localStorage.getItem("inbox_account") || ""; } catch (_) { return ""; }
  }

  function playPing() {
    try {
      const audio = new Audio(BEEP);
      audio.volume = 0.4;
      audio.play().catch(() => {});
    } catch (_) { /* brauzer bloklagan bo'lishi mumkin — jim o'tiladi */ }
  }

  function notifyDesktop(count) {
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    try {
      new Notification("AI yordam so'ramoqda", {
        body: `${count} ta suhbatga AI ishonchli javob berolmadi — operator ko'rib chiqishi kerak.`,
        tag: "ai-escalated",
      });
    } catch (_) { /* yo'q */ }
  }

  let lastCount = null;

  async function poll() {
    try {
      const acc = getAccountFilter();
      const qs = acc ? `?account=${encodeURIComponent(acc)}` : "";
      const res = await fetch(`/conversations/escalated-count${qs}`);
      if (!res.ok) return;
      const data = await res.json();
      const count = data.count || 0;
      const badge = document.getElementById("escalatedBadge");
      if (badge) {
        badge.textContent = count > 99 ? "99+" : String(count);
        badge.hidden = count === 0;
      }
      if (lastCount !== null && count > lastCount) {
        playPing();
        notifyDesktop(count);
      }
      lastCount = count;
    } catch (_) { /* tarmoq xatosi — keyingi pollda qayta urinadi */ }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const badge = document.getElementById("escalatedBadge");
    if (badge) {
      // Birinchi bosishda ruxsat so'raladi (foydalanuvchi harakati bilan —
      // brauzer so'ralmagan holda ruxsat so'rashni bloklaydi/yomon ko'radi).
      badge.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        if ("Notification" in window && Notification.permission === "default") {
          Notification.requestPermission();
        }
        location.href = "/?view=escalated";
      });
    }
    poll();
    setInterval(poll, 8000);
  });
})();
