const inboxPath = "/admin/issue-reports/";

self.addEventListener("push", (event) => {
  event.waitUntil(self.registration.showNotification("CAPSU Issue Reports", {
    body: "A new evaluator issue is ready for review.",
    icon: "/capsu-logo.webp",
    tag: "capsu-issue-reports",
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil((async () => {
    const inbox = new URL(inboxPath, self.location.origin).href;
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const existing = windows.find((client) => client.url === inbox);
    if (existing) return existing.focus();
    return self.clients.openWindow(inbox);
  })());
});
