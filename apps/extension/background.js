// Send message to the local Python WebSocket Server
function sendWebSocketMessage(payload) {
  const socket = new WebSocket("ws://127.0.0.1:8765");
  
  socket.onopen = () => {
    socket.send(JSON.stringify(payload));
    // Wait briefly for data transmission buffer before closing
    setTimeout(() => {
      socket.close();
    }, 50);
  };
  
  socket.onerror = (err) => {
    console.error("Nextlun WebSocket Connection Failed:", err);
  };
}

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.action === "slide_changed") {
    sendWebSocketMessage({ action: "sync_slide", slide: request.slide });
    sendResponse({ status: "processed" });
  } else if (request.action === "toggle_record") {
    sendWebSocketMessage({ action: "toggle_record" });
    sendResponse({ status: "processed" });
  }
  return true;
});
