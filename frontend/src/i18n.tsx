import { createContext, useContext } from "react";

export type Lang = "sw" | "en";

const dict: Record<Lang, Record<string, string>> = {
  en: {
    appName: "MediTrack", login: "Login", username: "Username", password: "Password", signIn: "Sign in",
    logout: "Log out", wrongLogin: "Wrong username or password", welcome: "Welcome",
    dashboard: "Dashboard", stock: "Stock & GRN", pos: "Dispense (POS)", sales: "Sales & Returns",
    recalls: "Recalls", ops: "Expenses & Cold chain", reports: "Reports",
    expiring: "Expiring batches", lowStock: "Low stock", quarantined: "Quarantined", none: "None",
    days: "days left", level: "Alert level", qty: "Qty", batch: "Batch", expiry: "Expiry", medicine: "Medicine",
    search: "Search name, brand, SKU or barcode", addMedicine: "Add medicine", sku: "SKU", generic: "Generic name",
    brand: "Brand name", form: "Dosage form", strength: "Strength", drugClass: "Drug class", otc: "OTC",
    prescription: "Prescription", controlled: "Controlled", baseUnit: "Base unit", reorderLevel: "Reorder level",
    save: "Save", saved: "Saved", grn: "Receive stock (GRN)", batchNo: "Batch no", supplier: "Supplier",
    mfgDate: "Manufacture date", costPrice: "Cost price (TZS)", sellingPrice: "Selling price (TZS)",
    stockQty: "Stock", stockValue: "Value", status: "Status", receive: "Receive", cart: "Cart",
    addToCart: "Add", customer: "Customer name", prescriber: "Prescriber name", paid: "Amount paid (TZS)",
    total: "Total", submit: "Complete sale", receipt: "Receipt", print: "Print", newSale: "New sale",
    returnItem: "Return", returnQty: "Return qty", destination: "Destination", saleable: "Saleable stock",
    quarantine: "Quarantine", todaySales: "Today's sales", receiptNo: "Receipt", voidSale: "Void sale",
    recallBatch: "Recall a batch", reason: "Reason", trace: "Trace batch", receiptsList: "Who received this batch",
    close: "Close", date: "Date", expense: "Expense", title: "Title", category: "Category", amount: "Amount (TZS)",
    addExpense: "Add expense", temperature: "Temperature log", storageUnit: "Storage unit", tempC: "Temp (°C)",
    excursion: "Excursion!", ok: "OK", period: "Period", daily: "Daily", monthly: "Monthly", yearly: "Yearly",
    revenue: "Revenue", cogs: "Cost of goods", grossProfit: "Gross profit", expenses: "Expenses",
    expiredLoss: "Expired loss", netProfit: "Net profit", stockValuation: "Stock valuation",
    salesCount: "Number of sales", byMethod: "Collected by method", exportCsv: "Export CSV",
    error: "Error", noData: "No data", prescriberRequired: "Prescriber name is required for this medicine",
    cartEmpty: "Cart is empty", language: "Language", lowStockTag: "LOW", allBatchesOk: "All good",
    apply: "Apply", close2: "Close", recalled: "RECALLED", expired: "EXPIRED", active: "ACTIVE",
    quarantinedTag: "QUARANTINED", balance: "Balance due", change: "Change",
  },
  sw: {
    appName: "MediTrack", login: "Ingia", username: "Jina la mtumiaji", password: "Nenosiri", signIn: "Ingia",
    logout: "Toka", wrongLogin: "Jina au nenosiri si sahihi", welcome: "Karibu",
    dashboard: "Dashibodi", stock: "Stoo & Mzigo", pos: "Kuuza (POS)", sales: "Mauzo & Marejesho",
    recalls: "Recall", ops: "Matumizi & Friji", reports: "Ripoti",
    expiring: "Dawa zinazokaribia kuisha", lowStock: "Stoo imepungua", quarantined: "Zimefungiwa", none: "Hakuna",
    days: "siku zimebaki", level: "Kiwango cha tahadhari", qty: "Idadi", batch: "Batch", expiry: "Tarehe ya kuisha",
    medicine: "Dawa", search: "Tafuta jina, brand, SKU au barcode", addMedicine: "Ongeza dawa", sku: "SKU",
    generic: "Jina la generic", brand: "Jina la brand", form: "Aina ya dawa", strength: "Kipimo",
    drugClass: "Aina ya dawa", otc: "Bila cheti (OTC)", prescription: "Cheti cha daktari", controlled: "Inadhibitiwa",
    baseUnit: "Kipimo cha msingi", reorderLevel: "Kiwango cha kuagiza upya", save: "Hifadhi", saved: "Imehifadhiwa",
    grn: "Pokea mzigo (GRN)", batchNo: "Namba ya batch", supplier: "Msambazaji",
    mfgDate: "Tarehe ya kutengenezwa", costPrice: "Bei ya kununua (TZS)", sellingPrice: "Bei ya kuuza (TZS)",
    stockQty: "Stoo", stockValue: "Thamani", status: "Hali", receive: "Pokea", cart: "Kikapu",
    addToCart: "Ongeza", customer: "Jina la mteja", prescriber: "Jina la daktari", paid: "Kiasi kilicholipwa (TZS)",
    total: "Jumla", submit: "Kamilisha mauzo", receipt: "Risiti", print: "Chapisha", newSale: "Mauzo mapya",
    returnItem: "Rejesha", returnQty: "Idadi ya kurejesha", destination: "Mahali pa kurudisha",
    saleable: "Stoo inayouzika", quarantine: "Quarantine", todaySales: "Mauzo ya leo", receiptNo: "Risiti",
    voidSale: "Futa mauzo", recallBatch: "Recall ya batch", reason: "Sababu", trace: "Fuatilia batch",
    receiptsList: "Waliopokea batch hii", close: "Funga", date: "Tarehe", expense: "Matumizi", title: "Maelezo",
    category: "Aina", amount: "Kiasi (TZS)", addExpense: "Ongeza matumizi", temperature: "Kumbukumbu ya joto",
    storageUnit: "Kifaa cha kuhifadhia", tempC: "Joto (°C)", excursion: "Joto limevuka mpaka!", ok: "Sawa",
    period: "Kipindi", daily: "Siku", monthly: "Mwezi", yearly: "Mwaka", revenue: "Mapato",
    cogs: "Gharama ya bidhaa", grossProfit: "Faida ghafi", expenses: "Matumizi", expiredLoss: "Hasara ya kuisha",
    netProfit: "Faida halisi", stockValuation: "Thamani ya stoo", salesCount: "Idadi ya mauzo",
    byMethod: "Malipo kwa njia", exportCsv: "Pakua CSV", error: "Hitilafu", noData: "Hakuna data",
    prescriberRequired: "Jina la daktari linahitajika kwa dawa hii", cartEmpty: "Kikapu ni tupu",
    language: "Lugha", lowStockTag: "CHINI", allBatchesOk: "Yote sawa", apply: "Tumia", close2: "Funga",
    recalled: "IMEREJESHWA", expired: "IMEKWISHA", active: "INATUMIKA", quarantinedTag: "IMEFUNGIWA",
    balance: "Deni lililobaki", change: "Chenji", voided: "Imefutwa",
  },
};

type Ctx = { lang: Lang; t: (k: string) => string; setLang: (l: Lang) => void };

export const LangCtx = createContext<Ctx>({ lang: "sw", t: (k) => k, setLang: () => {} });
export const useT = () => useContext(LangCtx);

export function makeT(lang: Lang) {
  return (key: string) => dict[lang][key] ?? dict.en[key] ?? key;
}

export const money = (n: number | string) =>
  new Intl.NumberFormat("en-TZ", { style: "currency", currency: "TZS", maximumFractionDigits: 0 }).format(Number(n));

export const dateTz = (iso: string) =>
  new Date(iso).toLocaleString("sw-TZ", { timeZone: "Africa/Dar_es_Salaam" });
