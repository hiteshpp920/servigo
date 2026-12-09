/* ==========================================================================
   ServiGo — shared behavior (loaded on every page)
   ========================================================================== */

document.addEventListener('DOMContentLoaded', () => {

  /* ---- Mobile nav toggle ---- */
  const navToggle = document.getElementById('navToggle');
  const mainNav = document.getElementById('mainNav');

  if (navToggle && mainNav) {
    navToggle.addEventListener('click', () => {
      const isOpen = mainNav.classList.toggle('is-open');
      navToggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
    });

    // close menu when a link inside it is clicked
    mainNav.querySelectorAll('a').forEach(link => {
      link.addEventListener('click', () => {
        mainNav.classList.remove('is-open');
        navToggle.setAttribute('aria-expanded', 'false');
      });
    });

    // close menu on outside click
    document.addEventListener('click', (e) => {
      if (!mainNav.contains(e.target) && !navToggle.contains(e.target)) {
        mainNav.classList.remove('is-open');
        navToggle.setAttribute('aria-expanded', 'false');
      }
    });
  }

  /* ---- Home hero search: forward fields as query params to services.html ---- */
  const jobTicketForm = document.querySelector('.job-ticket-form');
  if (jobTicketForm) {
    jobTicketForm.addEventListener('submit', (e) => {
      e.preventDefault();
      const service = jobTicketForm.querySelector('#service')?.value || '';
      const location = jobTicketForm.querySelector('#location')?.value || '';
      const when = jobTicketForm.querySelector('#when')?.value || '';
      const params = new URLSearchParams({ service, location, when });
      window.location.href = `/services?${params.toString()}`;
    });
  }

  /* ---- Password show/hide toggle ---- */
  document.querySelectorAll('.password-toggle').forEach(btn => {
    btn.addEventListener('click', () => {
      const input = document.getElementById(btn.dataset.target);
      if (!input) return;
      const isHidden = input.type === 'password';
      input.type = isHidden ? 'text' : 'password';
      btn.textContent = isHidden ? 'Hide' : 'Show';
    });
  });

});
