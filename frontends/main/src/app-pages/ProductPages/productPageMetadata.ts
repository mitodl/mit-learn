import type { FetchQueryOptions, QueryKey } from "@tanstack/react-query"
import type { Metadata } from "next"
import { DEFAULT_RESOURCE_IMG } from "ol-utilities"
import {
  safeGenerateMetadata,
  standardizeMetadata,
  MetadataNotFound,
} from "@/common/metadata"
import { getQueryClient } from "@/app/getQueryClient"

type MetadataProduct = {
  title: string
  page?: {
    description?: string | null
    feature_image_src?: string | null
  } | null
}

type ProductList = { results: MetadataProduct[] }
/** The SEO fields editors set on a Wagtail page's Promote tab. */
type WagtailPageSeo = {
  seo_title?: string | null
  search_description?: string | null
}
type WagtailPageList = { items: { meta?: WagtailPageSeo | null }[] }

type ProductPageMetadataOptions<
  TProductList extends ProductList,
  TPageList extends WagtailPageList,
  TProductsKey extends QueryKey,
  TPagesKey extends QueryKey,
> = {
  /** The live course/program list query, filtered to this readable_id. */
  productsQuery: FetchQueryOptions<
    TProductList,
    Error,
    TProductList,
    TProductsKey
  >
  /** The Wagtail pages query for the same readable_id. */
  wagtailPagesQuery: FetchQueryOptions<TPageList, Error, TPageList, TPagesKey>
}

/**
 * generateMetadata for a course or program product page.
 *
 * Fetches the product and its Wagtail page in parallel. The product is
 * required: none means a 404. The Wagtail page only supplies the SEO fields
 * from its Promote tab: a non-blank "Title tag" (seo_title) replaces the
 * product's title, and a non-blank "Meta description" (search_description)
 * replaces the product's description. A failed or empty lookup falls back to
 * the product's own title and description rather than costing the page its
 * metadata.
 */
export const productPageMetadata = <
  TProductList extends ProductList,
  TPageList extends WagtailPageList,
  TProductsKey extends QueryKey,
  TPagesKey extends QueryKey,
>({
  productsQuery,
  wagtailPagesQuery,
}: ProductPageMetadataOptions<
  TProductList,
  TPageList,
  TProductsKey,
  TPagesKey
>): Promise<Metadata> =>
  safeGenerateMetadata(async () => {
    const queryClient = getQueryClient()

    const [{ results: products }, wagtailPage] = await Promise.all([
      queryClient.fetchQuery(productsQuery),
      queryClient
        .fetchQuery(wagtailPagesQuery)
        .then((pages) => pages.items[0])
        .catch(() => undefined),
    ])

    if (products.length === 0) {
      throw new MetadataNotFound()
    }
    const [product] = products

    return standardizeMetadata({
      title: wagtailPage?.meta?.seo_title?.trim() || product.title,
      description:
        wagtailPage?.meta?.search_description?.trim() ||
        product.page?.description ||
        undefined,
      image: product.page?.feature_image_src || DEFAULT_RESOURCE_IMG,
    })
  })
