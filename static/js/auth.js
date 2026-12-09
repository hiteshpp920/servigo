/* ==========================================================================
   ServiGo — login.html / register.html
   Role toggle (customer vs provider) sets a hidden field so the server
   knows which role to save. Forms now submit for real (to Flask), so we
   only do lightweight required-field checks before letting the browser
   submit — we don't intercept/prevent submission anymore.
   ========================================================================== */

document.addEventListener('DOMContentLoaded', () => {

  const roleToggle = document.querySelector('.role-toggle');

  if (roleToggle) {
    const tabs = Array.from(roleToggle.querySelectorAll('a'));
    const providerFields = document.getElementById('providerFields');
    const roleInput = document.getElementById('role');
    const lede = document.querySelector('.form-ticket .lede');

    tabs.forEach(tab => {
      tab.addEventListener('click', (e) => {
        e.preventDefault();
        tabs.forEach(t => t.classList.remove('is-active'));
        tab.classList.add('is-active');

        // Use the tab's id (tabProvider / tabCustomer) when available —
        // matching on text alone was unreliable ("provide" vs "provider").
        const isProvider = tab.id === 'tabProvider' || tab.textContent.toLowerCase().includes('provider');

        if (providerFields) {
          providerFields.style.display = isProvider ? 'block' : 'none';
        }
        if (roleInput) {
          roleInput.value = isProvider ? 'provider' : 'customer';
        }
        if (lede) {
          lede.textContent = isProvider
            ? 'Providers go through a quick verification after this step before appearing in search.'
            : "As a customer, you're set up to book in the next two minutes.";
        }
      });
    });
  }

});