import React from "react"
import { Preview } from "@storybook/nextjs-vite"
import { ThemeProvider } from "@mitodl/smoot-design"
import { Global, MITLearnGlobalStyles } from "ol-components"

/** Inline code in stories, set off from the text around it. Storybook's docs blocks style their own. */
const inlineCode = {
  ":not(pre) > code": {
    backgroundColor: "#EAF1FF",
    padding: "1px 4px",
    borderRadius: "3px",
  },
}

const preview: Preview = {
  decorators: [
    (Story) => (
      <ThemeProvider>
        <MITLearnGlobalStyles />
        <Global styles={inlineCode} />
        <Story />
      </ThemeProvider>
    ),
  ],
}

export default preview
