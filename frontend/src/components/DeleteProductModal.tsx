"use client";

import React from "react";
import { motion, AnimatePresence } from "framer-motion";
import { AlertTriangle, Loader2, Trash2 } from "lucide-react";

interface DeleteProductModalProps {
  isOpen: boolean;
  productTitle: string;
  isDeleting: boolean;
  springTransition: any;
  onClose: () => void;
  onConfirmDelete: () => void;
}

export function DeleteProductModal({
  isOpen,
  productTitle,
  isDeleting,
  springTransition,
  onClose,
  onConfirmDelete,
}: DeleteProductModalProps) {
  React.useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Body scroll locking when open
  React.useEffect(() => {
    if (isOpen) {
      const orig = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = orig;
      };
    }
  }, [isOpen]);

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4"
        >
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-modal-title"
            initial={{ scale: 0.9, opacity: 0, y: 15 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={{ scale: 0.92, opacity: 0, y: 10 }}
            transition={springTransition}
            className="apple-glass rounded-3xl p-6 sm:p-8 max-w-md w-full shadow-2xl border border-rose-500/20 text-center"
          >
            <div className="w-12 h-12 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-rose-400 flex items-center justify-center mx-auto mb-4">
              <AlertTriangle className="w-6 h-6 stroke-[2.5]" />
            </div>

            <h3 id="delete-modal-title" className="text-lg font-bold text-white tracking-tight mb-2">
              Remove This Product?
            </h3>
            <p className="text-xs text-zinc-400 mb-6 leading-relaxed">
              Are you sure you want to stop tracking <strong>&quot;{productTitle}&quot;</strong>? This will remove all store listings, historical price points, and review telemetry.
            </p>

            <div className="flex items-center justify-center gap-3">
              <button
                type="button"
                aria-label="Cancel product deletion"
                onClick={onClose}
                className="apple-button px-5 py-2.5 rounded-full text-xs font-medium text-zinc-400 hover:text-white transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                aria-label="Confirm product deletion"
                disabled={isDeleting}
                onClick={onConfirmDelete}
                className="apple-button flex items-center gap-2 px-6 py-2.5 rounded-full text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white shadow-lg shadow-rose-600/30 transition-all disabled:opacity-50"
              >
                {isDeleting ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Removing...</span>
                  </>
                ) : (
                  <>
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Confirm Remove</span>
                  </>
                )}
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
