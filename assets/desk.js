window.addEventListener("load",()=>{
  // Django builds these filtering controls when the page loads.
  for(const hint of document.querySelectorAll(".selector-filter .search-label-icon")){
    hint.setAttribute("role","img")
    const input=hint.closest("label")?.control
    if(input)input.setAttribute("aria-label",hint.getAttribute("aria-label"))
  }
  for (const row of document.querySelectorAll(".datetime")) {
    const name=row.closest(".form-row")?.querySelector("label")?.textContent.trim() || "Schedule"
    for(const field of row.querySelectorAll("input")){
      field.setAttribute("aria-label", name + (field.classList.contains("vDateField") ? " Date" : " Time"))
    }
  }
})
