/* ==========================================================================
   ServiGo — booking.html: live cost summary
   Form now submits to Flask for real, so this file only keeps the summary
   box (service name + price) in sync as the person changes the dropdown.
   ========================================================================== */

document.addEventListener('DOMContentLoaded', () => {

  const serviceSelect = document.getElementById('service-select');
  const summaryService = document.getElementById('summaryService');
  const summaryRate = document.getElementById('summaryRate');
  const summaryTotal = document.getElementById('summaryTotal');
  const serviceNameInput = document.getElementById('serviceName');

  if (serviceSelect) {
    serviceSelect.addEventListener('change', () => {
      const selected = serviceSelect.options[serviceSelect.selectedIndex];
      const label = selected.dataset.name || selected.textContent.split(' — ')[0];
      const price = selected.value;

      if (summaryService) summaryService.textContent = label;
      if (summaryRate) summaryRate.textContent = `₹${price}`;
      if (summaryTotal) summaryTotal.textContent = `₹${price}`;
      if (serviceNameInput) serviceNameInput.value = label;
    });
  }

});