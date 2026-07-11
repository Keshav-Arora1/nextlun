let lastSlide = 1;

function getSlideNumber() {
  // Queries Google Slides filmstrip thumbnails
  const slides = document.querySelectorAll('.svg-filmstrip-element, [role="option"]');
  let selectedIndex = -1;
  
  for (let i = 0; i < slides.length; i++) {
    const isSelected = slides[i].classList.contains('svg-filmstrip-element-selected') || 
                       slides[i].getAttribute('aria-selected') === 'true' ||
                       slides[i].className.includes('selected');
    if (isSelected) {
      selectedIndex = i;
      break;
    }
  }
  
  // Fallback to URL hash parsing if thumbnails are not loaded/visible
  if (selectedIndex === -1) {
    const hash = window.location.hash;
    const match = hash.match(/slide=id\.([a-zA-Z0-9_]+)/);
    if (match) {
      // Return 1 as fallback, or try matching slide index
      return lastSlide;
    }
    return 1;
  }
  
  return selectedIndex + 1; // 1-indexed
}

function checkSlideChange() {
  const currentSlide = getSlideNumber();
  if (currentSlide !== lastSlide) {
    lastSlide = currentSlide;
    chrome.runtime.sendMessage({ action: "slide_changed", slide: currentSlide });
    console.log("Nextlun Presenter Sync: slide changed to " + currentSlide);
  }
}

// Set up event listeners for keys, clicks, hash changes, and interval polling
setInterval(checkSlideChange, 800);
window.addEventListener('hashchange', checkSlideChange);
window.addEventListener('click', checkSlideChange);
window.addEventListener('keydown', (e) => {
  if (['ArrowRight', 'ArrowLeft', 'Space', 'PageDown', 'PageUp'].includes(e.key)) {
    setTimeout(checkSlideChange, 150);
  }
});
