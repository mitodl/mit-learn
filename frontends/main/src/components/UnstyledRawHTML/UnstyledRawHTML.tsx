import DOMPurify from "isomorphic-dompurify"
import type { Config } from "isomorphic-dompurify"
import React, { memo } from "react"
import classnames from "classnames"
import { externalLinkProps } from "@/common/utils"

type UnstyledRawHTMLProps = {
  html: string
  className?: string
  Component?: React.ElementType
}

const SANITIZE_CONFIG: Config = {
  ADD_TAGS: ["iframe"],
  ADD_ATTR: [
    "allow",
    "allowfullscreen",
    "frameborder",
    "scrolling",
    "width",
    "height",
    "title",
    "referrerpolicy",
  ],
  ADD_URI_SAFE_ATTR: ["src"],
  ALLOWED_URI_REGEXP: /^(?:(?:https|mailto):)|^(?:data:image\/)/i,
}

/** Ends the accessible name of a link that opens in a new tab. */
const NEW_TAB_HINT = " (opens in a new tab)"

/**
 * Sanitizes the HTML. Links to other origins, except email (mailto:) links, get
 * target="_blank" and visually hidden text that tells screen readers they open
 * in a new tab. Both are added to the sanitized DOM, which is then serialized
 * once. Editing the serialized string instead is unsafe: some serializers
 * (older browsers, jest's jsdom) leave "<" and ">" raw inside attribute values,
 * so a string edit can turn attribute text into markup.
 */
const sanitizeHtml = (html: string): string => {
  const fragment = DOMPurify.sanitize(html, {
    ...SANITIZE_CONFIG,
    RETURN_DOM_FRAGMENT: true,
  })
  // Null when sanitizing removes the whole document, as htmlToPlainText notes.
  if (!fragment) return ""
  const doc = fragment.ownerDocument
  fragment.querySelectorAll<HTMLAnchorElement>("a[href]").forEach((anchor) => {
    // An email link opens the email app, not a page, so it keeps the default.
    // protocol is the parsed scheme, always lowercase, so "MAILTO:" matches.
    if (anchor.protocol === "mailto:") return
    const { target } = externalLinkProps(anchor.getAttribute("href") ?? "")
    if (!target) return
    anchor.setAttribute("target", target)
    // A span inside the link, not an aria-label: an aria-label would replace
    // the link's content, so an image link would lose its alt text.
    const hint = doc.createElement("span")
    // MITLearnGlobalStyles hides .raw-html .visually-hidden on screen.
    hint.className = "visually-hidden"
    hint.textContent = NEW_TAB_HINT
    anchor.append(hint)
  })
  const container = doc.createElement("div")
  container.append(fragment)
  return container.innerHTML
}

/**
 * Sanitizes an HTML string and renders it. Render HTML from the mitxonline CMS
 * through this component; external links in it, except email links, open in a
 * new tab, and screen readers announce that.
 */
const UnstyledRawHTML: React.FC<UnstyledRawHTMLProps> = memo(
  ({ html, className, Component = "div" }) => {
    return (
      <Component
        className={classnames("raw-html", className)}
        data-testid="raw"
        dangerouslySetInnerHTML={{ __html: sanitizeHtml(html) }}
      />
    )
  },
)

export default UnstyledRawHTML
export type { UnstyledRawHTMLProps }
