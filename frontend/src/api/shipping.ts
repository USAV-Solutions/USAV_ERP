/**
 * Shipping API service layer (ShipStation v2 rates, label buy/void, live carrier tracking lookup).
 */
import axiosClient from './axiosClient'
import { SHIPPING, TRACKING } from './endpoints'

export interface ShippingStatusResponse {
  ups_configured: boolean
  fedex_configured: boolean
  shipstation_configured: boolean
  shipstation_default_warehouse_id: string | null
}

export interface ShipToOverride {
  name?: string
  company_name?: string
  phone?: string
  address_line1?: string
  address_line2?: string
  city_locality?: string
  state_province?: string
  postal_code?: string
  country_code?: string
  address_residential_indicator?: 'yes' | 'no' | 'unknown'
}

export interface RateQuoteRequest {
  weight_oz: number
  length_in?: number
  width_in?: number
  height_in?: number
  insured_value?: number
  carrier_ids?: string[]
  warehouse_id?: string
  ship_to?: ShipToOverride
}

export interface RateQuote {
  rate_id: string
  carrier_id: string | null
  carrier_code: string | null
  carrier_friendly_name: string | null
  service_code: string | null
  service_type: string | null
  shipping_amount: number
  insurance_amount: number
  confirmation_amount: number
  other_amount: number
  total_amount: number
  currency: string
  delivery_days: number | null
  estimated_delivery_date: string | null
  guaranteed_service: boolean
  trackable: boolean
}

export interface RateQuoteResponse {
  order_id: number
  warehouse_id: string
  rates: RateQuote[]
  warnings: string[]
}

export interface PurchaseLabelRequest {
  rate_id: string
  label_format?: 'pdf' | 'zpl' | 'png'
  label_layout?: '4x6' | 'letter'
  allow_replace?: boolean
}

export interface PurchasedLabelResponse {
  order_id: number
  label_id: string
  tracking_number: string | null
  carrier: string | null
  carrier_code: string | null
  service_code: string | null
  shipping_cost: number | null
  currency: string
  label_download: Record<string, string>
  shipping_status: string
  zoho_sync_status: string
}

export interface VoidLabelResponse {
  order_id: number
  label_id: string
  voided: boolean
  approved: boolean | null
  message: string | null
  tracking_number: string | null
  shipping_status: string
}

export interface TrackingLookupResponse {
  tracking_number: string
  detected_carrier: 'UPS' | 'FEDEX' | 'USPS' | 'UNKNOWN'
  status: string
  mapped_shipping_status: string | null
  detail: string
  source: string
}

export async function getShippingStatus(): Promise<ShippingStatusResponse> {
  const { data } = await axiosClient.get<ShippingStatusResponse>(SHIPPING.STATUS)
  return data
}

export async function getOrderShippingRates(
  orderId: number,
  body: RateQuoteRequest,
): Promise<RateQuoteResponse> {
  const { data } = await axiosClient.post<RateQuoteResponse>(SHIPPING.ORDER_RATES(orderId), body)
  return data
}

export async function buyOrderShippingLabel(
  orderId: number,
  body: PurchaseLabelRequest,
): Promise<PurchasedLabelResponse> {
  const { data } = await axiosClient.post<PurchasedLabelResponse>(SHIPPING.ORDER_BUY_LABEL(orderId), body)
  return data
}

export async function voidOrderShippingLabel(orderId: number): Promise<VoidLabelResponse> {
  const { data } = await axiosClient.post<VoidLabelResponse>(SHIPPING.ORDER_VOID_LABEL(orderId))
  return data
}

export async function lookupTracking(trackingNumber: string): Promise<TrackingLookupResponse> {
  const { data } = await axiosClient.get<TrackingLookupResponse>(TRACKING.LOOKUP(trackingNumber))
  return data
}
