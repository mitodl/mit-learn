"use client"

import React, { useState } from "react"
import { useRouter } from "next-nprogress-bar"
import { styled } from "ol-components"
import { RiArrowRightLine, RiSearch2Line } from "@remixicon/react"
import { SearchField } from "@/page-components/SearchField/SearchField"
import { SEARCH, querifiedSearchUrl } from "@/common/urls"

/**
 * White, with a gray border, a search icon before the text and a red button
 * at the end. Phones leave out the icon. Focus shows the input's own dark
 * outline: the gray border alone is too faint against white.
 */
const StyledSearchField = styled(SearchField)(({ theme }) => ({
  "&&": {
    minHeight: "auto",
    padding: "0 0 0 24px",
    backgroundColor: theme.custom.colors.white,
    border: `2px solid ${theme.custom.colors.lightGray2}`,
    borderRadius: "4px",
    boxShadow: "none",
    ...theme.typography.body1,
    [theme.breakpoints.down("sm")]: {
      paddingLeft: "16px",
    },
  },
  "&&.Mui-focused": {
    borderColor: "transparent",
    outline: `2px solid ${theme.custom.colors.darkGray2}`,
    outlineOffset: "-2px",
  },
  "&& input": {
    padding: "16px 8px 16px 10px",
    // Without the icon, the text starts 16px in.
    [theme.breakpoints.down("sm")]: {
      padding: "12px 8px 12px 0",
    },
  },
}))

const SearchIcon = styled(RiSearch2Line)(({ theme }) => ({
  flexShrink: 0,
  width: "28px",
  height: "28px",
  color: theme.custom.colors.silverGrayDark,
  [theme.breakpoints.down("sm")]: {
    display: "none",
  },
}))

/** The submit button: red, the input's full height, square at the start. */
const submitClass = "SearchBox-submit"
const Root = styled.div(({ theme }) => ({
  [`.${submitClass}.${submitClass}`]: {
    width: "60px",
    color: theme.custom.colors.white,
    backgroundColor: theme.custom.colors.mitRed,
    svg: { width: "28px", height: "28px" },
    "&:hover:not(:disabled)": {
      backgroundColor: theme.custom.colors.red,
    },
    [theme.breakpoints.down("sm")]: {
      width: "48px",
      svg: { width: "24px", height: "24px" },
    },
  },
}))

type SearchBoxProps = {
  className?: string
  placeholder?: string
  /** Search filters kept with the query, such as free courses on Learn. */
  params?: Record<string, string>
}

/**
 * The search box at the top of the home page, and of the Explore, Learn and
 * Earn pages: submitting goes to the search page with the text as its query.
 */
const SearchBox: React.FC<SearchBoxProps> = ({
  className,
  placeholder = "What do you want to learn?",
  params = {},
}) => {
  const [text, setText] = useState("")
  const router = useRouter()
  return (
    <Root role="search" className={className}>
      <StyledSearchField
        fullWidth
        value={text}
        placeholder={placeholder}
        onChange={(event) => setText(event.target.value)}
        onClear={() => setText("")}
        onSubmit={(event) => {
          const query = event.target.value.trim()
          const search = query ? { ...params, q: query } : params
          router.push(
            Object.keys(search).length ? querifiedSearchUrl(search) : SEARCH,
          )
        }}
        startAdornment={<SearchIcon aria-hidden />}
        submitIcon={<RiArrowRightLine aria-hidden />}
        classNameSearch={submitClass}
      />
    </Root>
  )
}

export default SearchBox
export type { SearchBoxProps }
