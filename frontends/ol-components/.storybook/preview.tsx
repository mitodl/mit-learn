import React from "react"
import { Preview } from "@storybook/nextjs-vite"
import { ThemeProvider } from "@mitodl/smoot-design"
import { MITLearnGlobalStyles } from "ol-components"

const preview: Preview = {
  decorators: [
    (Story) => (
      <ThemeProvider>
        <MITLearnGlobalStyles />
        <Story />
      </ThemeProvider>
    ),
  ],
}

export default preview
