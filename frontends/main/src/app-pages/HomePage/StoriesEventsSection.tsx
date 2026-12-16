import React from "react"
import Image from "next/image"
import Link from "next/link"
import { Container, styled, truncateText } from "ol-components"
import { ButtonLink } from "@mitodl/smoot-design"
import { useNewsEventsList } from "api/hooks/newsEvents"
import type { EventFeedItem, NewsFeedItem } from "api/v0"
import { LocalDate } from "ol-utilities"
import { NEWS_LISTING } from "@/common/urls"
// The queries the home page route prefetches, so nothing is fetched again.
import { EVENTS_PARAMS, NEWS_PARAMS } from "./queryParams"

/** The design lists five events; the shared query fetches six. */
const EVENT_COUNT = 5

const Section = styled.section(({ theme }) => ({
  backgroundColor: theme.custom.colors.white,
  padding: "80px 0",
  [theme.breakpoints.down("md")]: {
    padding: "48px 0",
  },
}))

/** Centred, except on phones, where it lines up with the columns below. */
const Header = styled.div(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  gap: "10px",
  textAlign: "center",
  marginBottom: "40px",
  [theme.breakpoints.down("sm")]: {
    alignItems: "flex-start",
    gap: "8px",
    textAlign: "start",
  },
}))

const Title = styled.h2(({ theme }) => ({
  ...theme.typography.h2,
  color: theme.custom.colors.black,
  margin: 0,
  [theme.breakpoints.down("sm")]: {
    ...theme.typography.h3,
  },
}))

const StrapLine = styled.p(({ theme }) => ({
  ...theme.typography.body1,
  lineHeight: theme.typography.pxToRem(24),
  color: theme.custom.colors.silverGrayDark,
  margin: 0,
}))

const Columns = styled.div(({ theme }) => ({
  display: "flex",
  alignItems: "flex-start",
  gap: "24px",
  [theme.breakpoints.down("md")]: {
    flexDirection: "column",
    alignItems: "stretch",
    gap: "48px",
  },
}))

const Column = styled.section({
  display: "flex",
  flexDirection: "column",
  gap: "16px",
})

const StoriesColumn = styled(Column)({
  flex: "1 0 0",
  minWidth: 0,
})

const EventsColumn = styled(Column)(({ theme }) => ({
  flexShrink: 0,
  width: "408px",
  [theme.breakpoints.down("lg")]: {
    width: "320px",
  },
  [theme.breakpoints.down("md")]: {
    width: "auto",
  },
}))

const ColumnTitle = styled.h3(({ theme }) => ({
  ...theme.typography.h4,
  color: theme.custom.colors.black,
  margin: 0,
}))

/** The width of a story on phones, where the stories scroll sideways. */
const PHONE_STORY_WIDTH = 264

/**
 * A grid, except on phones, where the stories form one row that scrolls
 * sideways. The row runs to the screen's edges, past the container's 16px
 * padding, so the next story peeks in from the right.
 */
const StoryGrid = styled.ul(({ theme }) => ({
  listStyle: "none",
  margin: 0,
  padding: 0,
  display: "grid",
  gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
  gap: "28px 24px",
  [theme.breakpoints.down("lg")]: {
    gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
  },
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "none",
    gridAutoFlow: "column",
    gridAutoColumns: `${PHONE_STORY_WIDTH}px`,
    gap: "16px",
    margin: "0 -16px",
    padding: "0 16px",
    overflowX: "auto",
    scrollSnapType: "x mandatory",
    scrollPaddingInline: "16px",
    "> li": { scrollSnapAlign: "start" },
  },
}))

/** Hover: the title turns red, as on the site's other cards. */
const StoryLink = styled(Link)(({ theme }) => ({
  display: "flex",
  flexDirection: "column",
  height: "100%",
  overflow: "hidden",
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "8px",
  backgroundColor: theme.custom.colors.white,
  textDecoration: "none",
  "&:hover .story-title, &:focus-visible .story-title": {
    color: theme.custom.colors.red,
  },
}))

const StoryPhoto = styled.span(({ theme }) => ({
  position: "relative",
  flexShrink: 0,
  height: "170px",
  backgroundColor: theme.custom.colors.lightGray1,
}))

const StoryBody = styled.span({
  flex: "1 0 auto",
  display: "flex",
  flexDirection: "column",
  justifyContent: "space-between",
  gap: "16px",
  padding: "16px",
})

const StoryTitle = styled.span(({ theme }) => [
  {
    ...theme.typography.subtitle1,
    lineHeight: 1.5,
    color: theme.custom.colors.darkGray2,
    transition: "color 0.2s",
  },
  truncateText(2),
])

const Published = styled.span(({ theme }) => ({
  ...theme.typography.body3,
  color: theme.custom.colors.silverGrayDark,
  time: { color: theme.custom.colors.darkGray2 },
}))

const SeeAll = styled.div({
  display: "flex",
  justifyContent: "center",
  paddingTop: "24px",
})

/** `responsive` makes it the medium size on phones. */
const SeeAllButton = styled(ButtonLink)(({ theme }) => ({
  minWidth: "200px",
  [theme.breakpoints.down("sm")]: {
    minWidth: "160px",
  },
}))

const EventList = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
  display: "flex",
  flexDirection: "column",
  gap: "20px",
})

const EventLink = styled(Link)(({ theme }) => ({
  display: "flex",
  alignItems: "flex-start",
  gap: "16px",
  padding: "16px",
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "4px",
  backgroundColor: theme.custom.colors.white,
  textDecoration: "none",
  "&:hover .event-title, &:focus-visible .event-title": {
    color: theme.custom.colors.red,
  },
}))

const EventDate = styled.span(({ theme }) => ({
  flexShrink: 0,
  display: "flex",
  flexDirection: "column",
  alignItems: "center",
  justifyContent: "center",
  width: "60px",
  height: "60px",
  borderRadius: "4px",
  backgroundColor: theme.custom.colors.lightGray1,
}))

const EventMonth = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.mitRed,
  marginBottom: "-4px",
}))

const EventDay = styled.span(({ theme }) => ({
  ...theme.typography.h5,
  color: theme.custom.colors.black,
}))

const EventText = styled.span({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "4px",
})

const EventLabel = styled.span(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: theme.custom.colors.silverGrayDark,
}))

const EventTitle = styled.span(({ theme }) => [
  {
    ...theme.typography.subtitle1,
    lineHeight: 1.5,
    color: theme.custom.colors.darkGray2,
    transition: "color 0.2s",
  },
  truncateText(2),
])

const Story: React.FC<{ item: NewsFeedItem }> = ({ item }) => (
  <li>
    <StoryLink href={item.url}>
      <StoryPhoto>
        {item.image?.url && (
          <Image
            src={item.image.url}
            alt={item.image.alt || ""}
            fill
            sizes={`(max-width: 600px) ${PHONE_STORY_WIDTH}px, (max-width: 1280px) 50vw, 264px`}
            style={{ objectFit: "cover" }}
          />
        )}
      </StoryPhoto>
      <StoryBody>
        <StoryTitle className="story-title">{item.title}</StoryTitle>
        <Published>
          Published: <LocalDate date={item.news_details?.publish_date} />
        </Published>
      </StoryBody>
    </StoryLink>
  </li>
)

const Event: React.FC<{ item: EventFeedItem }> = ({ item }) => {
  const date = item.event_details?.event_datetime
  return (
    <li>
      <EventLink href={item.url}>
        {/* No date, no tile: an empty one would look broken. */}
        {date && (
          <EventDate>
            <EventMonth>
              <LocalDate date={date} format="MMM" />
            </EventMonth>
            <EventDay>
              <LocalDate date={date} format="DD" />
            </EventDay>
          </EventDate>
        )}
        <EventText>
          <EventLabel>Event</EventLabel>
          <EventTitle className="event-title">{item.title}</EventTitle>
        </EventText>
      </EventLink>
    </li>
  )
}

/**
 * The latest MIT stories, with upcoming events beside them. The redesign of
 * the home page's "MIT News & Events".
 */
const StoriesEventsSection: React.FC = () => {
  const { data: news } = useNewsEventsList(NEWS_PARAMS)
  const { data: events } = useNewsEventsList(EVENTS_PARAMS)

  if (!news || !events) return null
  const stories = news.results as NewsFeedItem[]
  const upcoming = (events.results as EventFeedItem[]).slice(0, EVENT_COUNT)

  return (
    <Section aria-labelledby="stories-events-title">
      <Container>
        <Header>
          <Title id="stories-events-title">MIT Stories & Events</Title>
          <StrapLine>
            See what&rsquo;s happening in the world of learning with the latest
            news, insights, and upcoming events at MIT.
          </StrapLine>
        </Header>
        <Columns>
          {stories.length > 0 && (
            <StoriesColumn aria-labelledby="stories-title">
              <ColumnTitle id="stories-title">Stories</ColumnTitle>
              <StoryGrid>
                {stories.map((item) => (
                  <Story key={item.id} item={item} />
                ))}
              </StoryGrid>
              <SeeAll>
                <SeeAllButton href={NEWS_LISTING} size="large" responsive>
                  See all stories
                </SeeAllButton>
              </SeeAll>
            </StoriesColumn>
          )}
          {upcoming.length > 0 && (
            <EventsColumn aria-labelledby="events-title">
              <ColumnTitle id="events-title">Events</ColumnTitle>
              <EventList>
                {upcoming.map((item) => (
                  <Event key={item.id} item={item} />
                ))}
              </EventList>
            </EventsColumn>
          )}
        </Columns>
      </Container>
    </Section>
  )
}

export default StoriesEventsSection
