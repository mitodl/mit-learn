import { act, waitFor } from "@testing-library/react"
import type { TiptapEditorHTMLElement } from "@tiptap/core"

/**
 * Put the editor's selection in `element`: a caret at the end of its content,
 * or, with `"all"`, a range over all of it. Follow with
 * `userEvent.keyboard(...)`, not `userEvent.type(...)`, which clicks the
 * element first and moves the selection again.
 *
 * A click can't place the caret under happy-dom. ProseMirror (1.43+) handles
 * the mousedown itself and finds the position from the click's coordinates,
 * and with no layout those always resolve to the start of the document.
 */
export const selectInEditor = async (
  element: Element,
  extent: "end" | "all" = "end",
) => {
  const root = element.closest<TiptapEditorHTMLElement>(".ProseMirror")
  const editor = root?.editor
  if (!editor) {
    throw new Error("Element is not inside a Tiptap editor")
  }
  // WebsiteContentEditor's onCreate moves the caret to the start of the
  // document and focuses the editor on a timer. A selection set before that
  // runs is replaced by it, so this waits for the editor to take focus, and
  // only works while the editor has it.
  await waitFor(() => {
    if (!editor.isFocused) throw new Error("The editor has not taken focus")
  })
  const from = editor.view.posAtDOM(element, 0)
  const to = editor.view.posAtDOM(element, element.childNodes.length)
  await act(async () => {
    editor.commands.setTextSelection(extent === "all" ? { from, to } : to)
  })
}
