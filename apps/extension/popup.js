document.getElementById('sync-btn').addEventListener('click', () => {
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    if (tabs[0]) {
      chrome.tabs.sendMessage(tabs[0].id, { action: "sync_slide" });
      const statusDiv = document.getElementById('status');
      statusDiv.innerText = "Triggered Slide Check";
      statusDiv.style.color = "#4ffbe3";
    }
  });
});

document.getElementById('toggle-record').addEventListener('click', () => {
  chrome.runtime.sendMessage({ action: "toggle_record" }, (response) => {
    const statusDiv = document.getElementById('status');
    if (response && response.status === "processed") {
      statusDiv.innerText = "Toggle Command Dispatched";
      statusDiv.style.color = "#4ffbe3";
    } else {
      statusDiv.innerText = "No Desktop client detected";
      statusDiv.style.color = "#ff6b6b";
    }
  });
});
