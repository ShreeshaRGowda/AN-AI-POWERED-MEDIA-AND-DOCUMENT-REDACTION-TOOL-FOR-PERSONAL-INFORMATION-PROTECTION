// Professional Custom Cursor
document.addEventListener("DOMContentLoaded", () => {
  const cursor = document.createElement("div")
  cursor.className = "cursor"
  document.body.appendChild(cursor)

  let mouseX = 0
  let mouseY = 0
  let cursorX = 0
  let cursorY = 0

  document.addEventListener("mousemove", (e) => {
    mouseX = e.clientX
    mouseY = e.clientY
  })

  function animateCursor() {
    const dx = mouseX - cursorX
    const dy = mouseY - cursorY

    cursorX += dx * 0.1
    cursorY += dy * 0.1

    cursor.style.left = cursorX + "px"
    cursor.style.top = cursorY + "px"

    requestAnimationFrame(animateCursor)
  }
  animateCursor()

  // Add hover effects
  const hoverElements = document.querySelectorAll("a, button, .btn, .upload-area, .card")
  hoverElements.forEach((element) => {
    element.addEventListener("mouseenter", () => {
      cursor.classList.add("hover")
    })
    element.addEventListener("mouseleave", () => {
      cursor.classList.remove("hover")
    })
  })
})
