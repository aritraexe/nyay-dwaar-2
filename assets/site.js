const one = s => document.querySelector(s)
const root = document.documentElement
const preferred = localStorage.getItem("appearance") || root.dataset.theme
root.dataset.theme = preferred === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : preferred
one(".theme").onclick = () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark"
  localStorage.setItem("appearance", root.dataset.theme)
}
const burger = one(".hamburger")
const menu = one("#mainnav")
const closeMenu = () => {
  menu.classList.remove("expanded")
  burger.setAttribute("aria-expanded", "false")
}
burger.onclick = () => {
  const open = menu.classList.toggle("expanded")
  burger.setAttribute("aria-expanded", String(open))
  if (open) menu.querySelector("a").focus()
}
const drops = document.querySelectorAll(".drop")
document.addEventListener("click", e => {
  for(const d of drops) if (!d.contains(e.target)) d.open = false
  if (!menu.contains(e.target) && !burger.contains(e.target)) closeMenu()
})
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return
  const d = one(".drop[open]")
  if (d) {
    d.open = false
    d.querySelector("summary").focus()
  } else if (menu.classList.contains("expanded")) {
    closeMenu()
    burger.focus()
  }
})
document.addEventListener("focusin",e=>{
  drops.forEach(d=>{if (!d.contains(e.target)) d.open=false})
})
const search = one("#searchbox")
one(".searchopen").onclick = e => {
  if (!search.showModal) return
  e.preventDefault()
  search.showModal()
}
one(".close").onclick = () => search.close()
search.onclick = e => { if (e.target === search) search.close() }
one(".errors")?.focus()
if (one(".access")) {
  const token = location.hash.slice(1)
  if (/^[a-f0-9-]{36}$/.test(token)) {
    history.replaceState(null,"",location.pathname)
    one(".access input[name=access]").value = token
    one(".access").submit()
  } else if (one(".access + p")) one(".access").style.display="none"
}
if (one(".court") && matchMedia("(pointer:fine) and (prefers-reduced-motion:no-preference)").matches){
  const art = one(".court img")
  one(".hero").onpointermove = e => {
    art.style.transform = "translate3d("+ (0.5-e.clientX/innerWidth)*10 +"px,"+ (0.5-e.clientY/innerHeight)*6 +"px,0) scale(1.012)"
  }
  one(".hero").onpointerleave = () => art.style.transform = ""
}
