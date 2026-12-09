/* ==========================================================================
   ServiGo — services.html: search + rating/price filter on real provider cards
   Category switching happens server-side (chips are real links).
   Mic button uses the browser's built-in speech recognition when available.
   ========================================================================== */

document.addEventListener('DOMContentLoaded', () => {

  const grid = document.querySelector('.list-grid');
  const searchInput = document.getElementById('searchInput') || document.querySelector('.field-search input');
  const resultsCount = document.querySelector('.results-head .count');

  const state = {
    query: '',
    minRating: 0,
    maxPrice: Infinity,
  };

  function applyFilters() {
    if (!grid) return;
    const cards = Array.from(grid.querySelectorAll('.provider-card'));
    let visibleCount = 0;

    cards.forEach(card => {
      const name = (card.dataset.name || '').toLowerCase();
      const trade = (card.dataset.trade || '').toLowerCase();
      const rating = parseFloat(card.dataset.rating || '0');
      const price = parseFloat(card.dataset.price || '0');

      let visible = true;

      if (state.query && !name.includes(state.query) && !trade.includes(state.query)) {
        visible = false;
      }
      if (rating < state.minRating) visible = false;
      if (price > state.maxPrice) visible = false;

      card.style.display = visible ? '' : 'none';
      if (visible) visibleCount++;
    });

    if (resultsCount) {
      resultsCount.textContent = `${visibleCount} result${visibleCount === 1 ? '' : 's'}`;
    }
  }

  if (searchInput) {
    searchInput.addEventListener('input', () => {
      state.query = searchInput.value.trim().toLowerCase();
      applyFilters();
    });
  }

  const filterPanel = document.querySelector('.filter-panel');
  if (filterPanel) {
    const groups = filterPanel.querySelectorAll('h4');
    groups.forEach(h4 => {
      const label = h4.textContent.trim();
      let el = h4.nextElementSibling;
      const rowsInGroup = [];
      while (el && el.tagName === 'LABEL') {
        rowsInGroup.push(el);
        el = el.nextElementSibling;
      }

      rowsInGroup.forEach(row => {
        const checkbox = row.querySelector('input[type="checkbox"]');
        if (!checkbox) return;

        checkbox.addEventListener('change', () => {
          rowsInGroup.forEach(r => {
            const cb = r.querySelector('input');
            if (cb !== checkbox) cb.checked = false;
          });

          if (label === 'Rating') {
            const text = row.textContent;
            if (!checkbox.checked) state.minRating = 0;
            else if (text.includes('4.5')) state.minRating = 4.5;
            else if (text.includes('4.0')) state.minRating = 4.0;
            else state.minRating = 0;
          }

          if (label === 'Price range') {
            const text = row.textContent;
            if (!checkbox.checked) state.maxPrice = Infinity;
            else if (text.includes('Under')) state.maxPrice = 300;
            else if (text.includes('300')) state.maxPrice = 600;
            else state.maxPrice = Infinity;
          }

          applyFilters();
        });
      });
    });
  }

  applyFilters();

  /* ---- Mic / voice search ---- */
  const micBtn = document.getElementById('micBtn');
  if (micBtn && searchInput) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
      // Browser doesn't support voice input — hide the button instead of
      // showing something that does nothing when clicked.
      micBtn.style.display = 'none';
    } else {
      const recognition = new SpeechRecognition();
      recognition.lang = 'en-IN';
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;

      let listening = false;

      micBtn.addEventListener('click', () => {
        if (listening) {
          recognition.stop();
          return;
        }
        recognition.start();
      });

      recognition.addEventListener('start', () => {
        listening = true;
        micBtn.classList.add('is-listening');
      });

      recognition.addEventListener('end', () => {
        listening = false;
        micBtn.classList.remove('is-listening');
      });

      recognition.addEventListener('result', (event) => {
        const transcript = event.results[0][0].transcript;
        searchInput.value = transcript;
        state.query = transcript.trim().toLowerCase();
        applyFilters();
      });

      recognition.addEventListener('error', () => {
        listening = false;
        micBtn.classList.remove('is-listening');
      });
    }
  }

});