import React from "react"
import Image from "next/image"
import { LinkAdapter, Skeleton, styled } from "ol-components"
import { RiAwardLine, RiPlayFill } from "@remixicon/react"
import { ResourceTypeEnum, type LearningResource } from "api"
import { useLearningResourceDetailSetCache } from "api/hooks/learningResources"
import { useInfiniteLearningPathItems } from "api/hooks/learningPaths"
import {
  DEFAULT_RESOURCE_IMG,
  formatDurationHuman,
  useImageWithFallback,
} from "ol-utilities"
import { resourceDrawerPushUrl } from "@/page-components/LearningResourceDrawer/resourceDrawerPushUrl"
import { learningResourceCardContent } from "@/page-components/ResourceCard/learningResourceCardContent"
import type { ResourceCardContent } from "@/page-components/ResourceCardView/ResourceCardView"
import { EARN, EXPLORE, LEARN } from "@/common/urls"
import CtaLink from "./CtaLink"
import { featuredItemsParams } from "./queryParams"

/** Each card features two items. */
const ITEM_COUNT = 2

/** Courses and programs: what Learn and Earn feature. */
const isCourseOrProgram = (resource: LearningResource) =>
  resource.resource_type === ResourceTypeEnum.Course ||
  resource.resource_type === ResourceTypeEnum.Program

/**
 * Explore: everything but courses and programs. Learn: free courses and
 * programs. Earn: paid ones. Each keeps the path's order.
 */
const sortIntoCards = (resources: LearningResource[]) => ({
  explore: resources.filter((r) => !isCourseOrProgram(r)).slice(0, ITEM_COUNT),
  learn: resources
    .filter((r) => isCourseOrProgram(r) && r.free)
    .slice(0, ITEM_COUNT),
  earn: resources
    .filter((r) => isCourseOrProgram(r) && !r.free)
    .slice(0, ITEM_COUNT),
})

type Pathway = {
  eyebrow: string
  title: string
  description: string
  linkLabel: string
  href: string
  /** The Earn card: dark gray, white text. */
  dark?: boolean
}

const EXPLORE_CARD: Pathway = {
  eyebrow: "Explore",
  title: "Free learning materials",
  description:
    "Ideas from MIT teaching and research, in videos, articles, podcasts, and more.",
  linkLabel: "Explore learning materials",
  href: EXPLORE,
}

const LEARN_CARD: Pathway = {
  eyebrow: "Learn",
  title: "Free MIT courses",
  description:
    "Study subjects in depth with free MIT courses, from approachable introductions to rigorous academic materials.",
  linkLabel: "Browse free courses",
  href: LEARN,
}

const EARN_CARD: Pathway = {
  eyebrow: "Earn",
  title: "Certificates and credentials",
  description:
    "Build practical expertise and earn an MIT certificate or credential through paid courses and programs.",
  linkLabel: "Browse certificates and credentials",
  href: EARN,
  dark: true,
}

/**
 * The line under the title: a video's length, a document's author, or a
 * course's or program's start, length and format. The start and format are
 * as on resource cards.
 */
const getDetail = (
  resource: LearningResource,
  metadata: ResourceCardContent["metadata"],
): React.ReactNode[] => {
  if (resource.resource_type === ResourceTypeEnum.Video) {
    return [formatDurationHuman(resource.video?.duration ?? "")].filter(Boolean)
  }
  if (resource.resource_type === ResourceTypeEnum.Document) {
    return [
      resource.content_files?.find((file) => file.content_author)
        ?.content_author ?? resource.offered_by?.name,
    ].filter(Boolean)
  }
  const starts = metadata.find((item) => item.label === "Starts")
  const format = metadata.find((item) => item.label === "Format")
  return [
    starts && <>Starts: {starts.value}</>,
    resource.duration,
    format?.value,
  ].filter(Boolean)
}

const Cards = styled.div(({ theme }) => ({
  display: "grid",
  gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
  gap: "24px",
  marginTop: "80px",
  [theme.breakpoints.down("md")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    marginTop: "48px",
  },
}))

/**
 * Colors by card: the Earn card is dark. Set once here, read by the parts
 * below.
 */
const Card = styled.div<{ $dark?: boolean }>(({ theme, $dark }) => {
  const { colors } = theme.custom
  return {
    "--card-bg": $dark ? colors.darkGray2 : colors.white,
    "--card-text": $dark ? colors.white : colors.darkGray2,
    "--card-muted": $dark ? colors.silverGrayLight : colors.silverGrayDark,
    "--card-rule": $dark ? colors.darkGray1 : colors.lightGray2,
    /** An item title's on hover: red on white, as it was on dark. */
    "--card-link-hover": $dark ? colors.white : colors.red,
    display: "flex",
    flexDirection: "column",
    gap: "24px",
    padding: "32px",
    backgroundColor: "var(--card-bg)",
    border: `1px solid ${colors.lightGray2}`,
    borderRadius: "8px",
    filter: "drop-shadow(0 12px 20px rgba(139, 149, 158, 0.25))",
    [theme.breakpoints.down("sm")]: {
      padding: "24px",
    },
  }
})

const Intro = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "10px",
})

const Eyebrow = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  textTransform: "uppercase",
  color: "var(--card-muted)",
  margin: 0,
}))

const CardTitle = styled.h2(({ theme }) => ({
  ...theme.typography.h4,
  color: "var(--card-text)",
  margin: 0,
}))

/** Three lines tall, so the cards' "Featured" lists line up. */
const Description = styled.p(({ theme }) => ({
  ...theme.typography.body2,
  color: "var(--card-muted)",
  minHeight: "54px",
  margin: 0,
  [theme.breakpoints.down("md")]: {
    minHeight: 0,
  },
}))

const Featured = styled.div({
  display: "flex",
  flexDirection: "column",
  flex: "1 0 auto",
})

const FeaturedLabel = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  fontWeight: theme.typography.fontWeightBold,
  color: "var(--card-muted)",
  paddingBottom: "8px",
  borderBottom: "1px solid var(--card-rule)",
  margin: 0,
}))

const Items = styled.ul({
  listStyle: "none",
  margin: 0,
  padding: 0,
})

/** The whole row is clickable, through the title's link. */
const Item = styled.li({
  position: "relative",
  display: "flex",
  gap: "16px",
  alignItems: "flex-start",
  padding: "16px 0",
  borderBottom: "1px solid var(--card-rule)",
})

const Thumbnail = styled.span({
  position: "relative",
  flexShrink: 0,
  width: "60px",
  height: "60px",
  overflow: "hidden",
  borderRadius: "4px",
})

const PlayIcon = styled.span({
  position: "absolute",
  top: "50%",
  left: "50%",
  transform: "translate(-50%, -50%)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  width: "24px",
  height: "24px",
  borderRadius: "50%",
  backgroundColor: "rgba(255, 255, 255, 0.25)",
  color: "#fff",
  svg: { width: "16px", height: "16px" },
})

const ItemText = styled.div({
  flex: "1 0 0",
  minWidth: 0,
  display: "flex",
  flexDirection: "column",
  gap: "8px",
})

const ItemHeading = styled.div({
  display: "flex",
  flexDirection: "column",
  gap: "4px",
})

const ItemType = styled.p(({ theme }) => ({
  ...theme.typography.subtitle3,
  color: "var(--card-muted)",
  margin: 0,
}))

const ItemTitle = styled.h3(({ theme }) => ({
  ...theme.typography.subtitle1,
  lineHeight: 1.5,
  color: "var(--card-text)",
  margin: 0,
  whiteSpace: "nowrap",
  overflow: "hidden",
  textOverflow: "ellipsis",
}))

/** Stretched over the row, so the thumbnail and details click through too. */
const ItemLink = styled(LinkAdapter)({
  color: "inherit",
  textDecoration: "none",
  "&::after": {
    content: '""',
    position: "absolute",
    inset: 0,
  },
  "&:hover": {
    color: "var(--card-link-hover)",
    textDecoration: "underline",
  },
})

const ItemDetail = styled.p(({ theme }) => ({
  ...theme.typography.body3,
  color: "var(--card-muted)",
  margin: 0,
}))

const PriceRow = styled.div({
  display: "flex",
  alignItems: "center",
  flexWrap: "wrap",
  gap: "8px",
})

const Price = styled.span(({ theme }) => ({
  ...theme.typography.subtitle2,
  color: "var(--card-text)",
}))

/**
 * White on both card colors. A paid item's certificate is dark, with an icon,
 * as on resource cards.
 */
const Badge = styled.span<{ $strong?: boolean }>(({ theme, $strong }) => ({
  display: "inline-flex",
  alignItems: "center",
  gap: "4px",
  padding: $strong ? "4px 8px 4px 6px" : "4px 8px",
  ...theme.typography.subtitle3,
  color: $strong
    ? theme.custom.colors.darkGray2
    : theme.custom.colors.silverGrayDark,
  backgroundColor: theme.custom.colors.white,
  border: `1px solid ${theme.custom.colors.lightGray2}`,
  borderRadius: "4px",
  whiteSpace: "nowrap",
  svg: { width: "12px", height: "12px", flexShrink: 0 },
}))

/** At the bottom, so the three cards' links line up whatever their items. */
const LinkRow = styled.div({
  marginTop: "auto",
  paddingTop: "24px",
})

const FeaturedItem: React.FC<{ resource: LearningResource }> = ({
  resource,
}) => {
  // Image, price, certificate and start as on resource cards.
  const { imageSrc, metadata, price } = learningResourceCardContent(resource)
  const image = useImageWithFallback(imageSrc, DEFAULT_RESOURCE_IMG)
  const onClick = useLearningResourceDetailSetCache(resource)
  const detail = getDetail(resource, metadata)
  const paid = price.tone === "dark"
  return (
    <Item>
      <Thumbnail>
        <Image
          src={image.src}
          unoptimized={image.unoptimized}
          onError={image.onError}
          alt=""
          fill
          sizes="60px"
          style={{ objectFit: "cover" }}
        />
        {resource.resource_type === ResourceTypeEnum.Video && (
          <PlayIcon aria-hidden>
            <RiPlayFill />
          </PlayIcon>
        )}
      </Thumbnail>
      <ItemText>
        <ItemHeading>
          <ItemType>{resource.resource_category}</ItemType>
          <ItemTitle title={resource.title}>
            {/* As resource cards: the resource's page for crawlers, its
                drawer on click. */}
            <ItemLink
              href={resource.learn_url}
              pushUrl={() => resourceDrawerPushUrl(resource)}
              onClick={onClick}
            >
              {resource.title}
            </ItemLink>
          </ItemTitle>
          {detail.length > 0 && (
            <ItemDetail>
              {detail.map((part, i) => (
                <React.Fragment key={i}>
                  {i > 0 && " · "}
                  {part}
                </React.Fragment>
              ))}
            </ItemDetail>
          )}
        </ItemHeading>
        <PriceRow>
          {price.primary && <Price>{price.primary}</Price>}
          {price.certificate && (
            <Badge $strong={paid}>
              {paid && <RiAwardLine aria-hidden />}
              {price.certificatePrice
                ? `${price.certificate}: ${price.certificatePrice}`
                : price.certificate}
            </Badge>
          )}
          {price.license && <Badge>{price.license}</Badge>}
        </PriceRow>
      </ItemText>
    </Item>
  )
}

const ItemSkeleton: React.FC = () => (
  <Item aria-hidden>
    <Skeleton variant="rectangular" width={60} height={60} />
    <ItemText>
      <Skeleton variant="text" width="30%" />
      <Skeleton variant="text" width="80%" />
      <Skeleton variant="text" width="50%" />
    </ItemText>
  </Item>
)

const PathwayCard: React.FC<{
  pathway: Pathway
  resources: LearningResource[]
  isLoading: boolean
}> = ({ pathway, resources, isLoading }) => {
  return (
    <Card
      $dark={pathway.dark}
      data-testid={`pathway-${pathway.eyebrow.toLowerCase()}`}
    >
      <Intro>
        <Eyebrow>{pathway.eyebrow}</Eyebrow>
        <CardTitle>{pathway.title}</CardTitle>
        <Description>{pathway.description}</Description>
      </Intro>
      <Featured>
        <FeaturedLabel>Featured</FeaturedLabel>
        <Items aria-busy={isLoading}>
          {isLoading
            ? Array.from({ length: ITEM_COUNT }, (_, i) => (
                <ItemSkeleton key={i} />
              ))
            : resources.map((resource) => (
                <FeaturedItem key={resource.id} resource={resource} />
              ))}
        </Items>
        <LinkRow>
          <CtaLink href={pathway.href} light={pathway.dark}>
            {pathway.linkLabel}
          </CtaLink>
        </LinkRow>
      </Featured>
    </Card>
  )
}

/** Explore, Learn and Earn: three ways in, each with two featured items. */
const PathwayCards: React.FC = () => {
  const params = featuredItemsParams()
  // The route prefetches the same query.
  const { data, isLoading } = useInfiniteLearningPathItems(
    params ?? { learning_resource_id: 0 },
    { enabled: !!params },
  )
  const { explore, learn, earn } = sortIntoCards(
    data?.pages[0]?.results.map((item) => item.resource) ?? [],
  )
  return (
    <Cards>
      <PathwayCard
        pathway={EXPLORE_CARD}
        resources={explore}
        isLoading={isLoading}
      />
      <PathwayCard
        pathway={LEARN_CARD}
        resources={learn}
        isLoading={isLoading}
      />
      <PathwayCard pathway={EARN_CARD} resources={earn} isLoading={isLoading} />
    </Cards>
  )
}

export default PathwayCards
