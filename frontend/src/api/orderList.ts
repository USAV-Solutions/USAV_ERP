import axiosClient from './axiosClient'
import { ORDERS } from './endpoints'

export type OrderListMessageStatus = 'success' | 'warning' | 'error'

export interface OrderListStatusResponse {
  date_folder_name: string
  daily_sheet_name: string
  credentials_found: boolean
  drive_token_found: boolean
  synology_configured: boolean
}

export interface OrderListUploadResponse {
  status: OrderListMessageStatus
  message: string
  daily_sheet_name: string
  date_folder_name: string
  orders_processed: number
  errors: string[]
}

export interface SplitLabelItem {
  platform: string
  order_number: string
  recipient_name: string
  tracking_number?: string | null
  match_reason: string
  filename: string
  url: string
}

export interface SplitPackingSlipItem {
  platform: string
  order_number: string
  recipient_name: string
  manual_url?: string | null
  manual_name?: string | null
  manual_type?: string | null
  manual_reason?: string | null
  filename: string
  url: string
}

export interface SplitSynologyItem {
  marketplace: string
  filename: string
  path: string
}

export interface SplitUnmatchedItem {
  doc_type: string
  source_file: string
  page_number: number
  reason: string
  filename: string
  url?: string | null
}

export interface SplitDocumentsReport {
  date_folder: string
  daily_sheet_name: string
  labels_uploaded: SplitLabelItem[]
  packing_slips_uploaded: SplitPackingSlipItem[]
  synology_uploaded?: SplitSynologyItem[]
  unmatched: SplitUnmatchedItem[]
  inserted_missing_orders?: string[]
  tracking_not_found_in_sheet?: string[]
  tracking_updated_rows: number
  manual_overrides_url?: string | null
  errors: string[]
}

export interface SplitDocumentsResponse {
  status: OrderListMessageStatus
  message: string
  daily_sheet_name: string
  date_folder_name: string
  report: SplitDocumentsReport
}

export interface RefreshManualsResponse {
  status: OrderListMessageStatus
  message: string
  count: number
}

export interface TransferFulfilledResponse {
  status: OrderListMessageStatus
  message: string
  daily_sheet_name: string
}

const LONG_TIMEOUT_MS = 600_000

export async function getOrderListStatus(): Promise<OrderListStatusResponse> {
  const { data } = await axiosClient.get<OrderListStatusResponse>(ORDERS.ORDER_LIST_STATUS)
  return data
}

export async function uploadOrderList(file: File): Promise<OrderListUploadResponse> {
  const formData = new FormData()
  formData.append('file', file)
  const { data } = await axiosClient.post<OrderListUploadResponse>(
    ORDERS.ORDER_LIST_UPLOAD,
    formData,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: LONG_TIMEOUT_MS,
    }
  )
  return data
}

export async function splitOrderDocuments(params: {
  dateFolder: string
  packingSlips: File[]
  labels: File[]
}): Promise<SplitDocumentsResponse> {
  const formData = new FormData()
  formData.append('date_folder', params.dateFolder)
  params.packingSlips.forEach((f) => formData.append('packing_slips', f))
  params.labels.forEach((f) => formData.append('labels', f))
  const { data } = await axiosClient.post<SplitDocumentsResponse>(
    ORDERS.ORDER_LIST_SPLIT_DOCUMENTS,
    formData,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: LONG_TIMEOUT_MS,
    }
  )
  return data
}

export async function refreshManualCatalog(): Promise<RefreshManualsResponse> {
  const { data } = await axiosClient.post<RefreshManualsResponse>(
    ORDERS.ORDER_LIST_REFRESH_MANUALS,
    undefined,
    { timeout: LONG_TIMEOUT_MS }
  )
  return data
}

export async function transferFulfilledOrders(): Promise<TransferFulfilledResponse> {
  const { data } = await axiosClient.post<TransferFulfilledResponse>(
    ORDERS.ORDER_LIST_TRANSFER_FULFILLED,
    undefined,
    { timeout: LONG_TIMEOUT_MS }
  )
  return data
}
