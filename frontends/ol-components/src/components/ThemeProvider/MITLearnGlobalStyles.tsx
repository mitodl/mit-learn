"use client"

import React from "react"
import { css, Global, Theme } from "@emotion/react"

export const HEADER_HEIGHT = 72
export const HEADER_HEIGHT_MD = 60
export const FOOTER_HEIGHT = 132
export const FOOTER_HEIGHT_MD = 174

const pageCss = (theme: Theme) => css`
  html {
    font-family: ${theme.typography.body1.fontFamily};
    color: ${theme.typography.body1.color};
    scroll-padding-top: ${HEADER_HEIGHT}px;
    ${theme.breakpoints.down("md")} {
      scroll-padding-top: ${HEADER_HEIGHT_MD}px;
    }
  }

  body {
    background-color: ${theme.custom.colors.lightGray1};
    margin: 0;
    padding: 0;
  }

  * {
    box-sizing: border-box;
  }

  a {
    text-decoration: none;
    color: inherit;
  }

  .raw-html a {
    text-decoration: underline;
    color: ${theme.custom.colors.darkGray2};
    font-weight: ${theme.typography.fontWeightMedium};

    &:hover {
      text-decoration: none;
    }
  }

  /* Screen-reader-only text in raw HTML, such as the "(opens in a new tab)"
     that UnstyledRawHTML adds to external links. The same rules as
     smoot-design's VisuallyHidden, which can't be used inside an HTML string. */
  .raw-html .visually-hidden {
    clip-path: inset(100%);
    clip: rect(1px, 1px, 1px, 1px);
    height: 1px;
    overflow: hidden;
    position: absolute;
    white-space: nowrap;
    width: 1px;
  }

  h1 {
    font-size: ${theme.typography.h1.fontSize};
  }

  h2 {
    font-size: ${theme.typography.h2.fontSize};
  }

  h4 {
    font-size: ${theme.typography.h4.fontSize};
  }
`

const MITLearnGlobalStyles: React.FC = () => {
  return <Global styles={pageCss}></Global>
}

export { MITLearnGlobalStyles }
