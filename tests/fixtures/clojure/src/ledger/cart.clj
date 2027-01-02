(ns ledger.cart
  (:require [ledger.fee-table :as fees :refer [floor-price]]))
(defn subtotal [] 6)
(defn quote-total
  ([] (fees/charge (subtotal)))
  ([subtotal] (fees/charge (subtotal))))
(defn pair [] (+ (floor-price) (fees/floor-price)))
(defn shadow [] (let [subtotal (constantly (subtotal))] (subtotal)))
(defn quiet [] (comment (subtotal)) #_(subtotal) '(subtotal))
