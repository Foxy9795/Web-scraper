"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  X,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  ChevronLeft,
  ChevronRight,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { getOptimizedImageUrl } from "@/lib/api";

interface ImageZoomModalProps {
  isOpen: boolean;
  onClose: () => void;
  images: string[];
  initialIndex?: number;
  productTitle: string;
  category?: string;
}

export const ImageZoomModal: React.FC<ImageZoomModalProps> = ({
  isOpen,
  onClose,
  images,
  initialIndex = 0,
  productTitle,
  category,
}) => {
  const [currentIndex, setCurrentIndex] = useState(initialIndex);
  const [scale, setScale] = useState(1);
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState({ x: 0, y: 0 });
  const [isFullscreen, setIsFullscreen] = useState(false);

  const containerRef = useRef<HTMLDivElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);

  // Sync index when initialIndex or isOpen changes
  useEffect(() => {
    if (isOpen) {
      setCurrentIndex(initialIndex);
      setScale(1);
      setPosition({ x: 0, y: 0 });
    }
  }, [isOpen, initialIndex]);

  // Reset zoom & pan when image changes
  useEffect(() => {
    setScale(1);
    setPosition({ x: 0, y: 0 });
  }, [currentIndex]);

  const handleZoomIn = useCallback(() => {
    setScale((prev) => Math.min(prev + 0.5, 4));
  }, []);

  const handleZoomOut = useCallback(() => {
    const next = Math.max(scale - 0.5, 1);
    setScale(next);
    if (next === 1) setPosition({ x: 0, y: 0 });
  }, [scale]);

  const handleResetZoom = useCallback(() => {
    setScale(1);
    setPosition({ x: 0, y: 0 });
  }, []);

  const handlePrevImage = useCallback(() => {
    setCurrentIndex((prev) => (prev > 0 ? prev - 1 : images.length - 1));
  }, [images.length]);

  const handleNextImage = useCallback(() => {
    setCurrentIndex((prev) => (prev < images.length - 1 ? prev + 1 : 0));
  }, [images.length]);

  // A single click on the picture zooms in toward the clicked point (2.5x) and a click again zooms back out, like the zoom of a chat's image viewer. A press that moved
  // (a drag to pan) is not a click.
  const downAt = useRef({ x: 0, y: 0 });
  const handleImageClick = (e: React.MouseEvent) => {
    if (Math.hypot(e.clientX - downAt.current.x, e.clientY - downAt.current.y) > 5) return;
    if (scale > 1) {
      handleResetZoom();
      return;
    }
    const next = 2.5;
    const box = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const dx = e.clientX - (box.left + box.width / 2);
    const dy = e.clientY - (box.top + box.height / 2);
    setScale(next);
    setPosition({ x: dx * (1 - next), y: dy * (1 - next) });      // the clicked point stays under the cursor
  };

  // Mouse wheel zoom
  const handleWheel = (e: React.WheelEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const next = e.deltaY < 0 ? Math.min(scale + 0.25, 4) : Math.max(scale - 0.25, 1);
    setScale(next);
    if (next === 1) setPosition({ x: 0, y: 0 });
  };

  // Drag to pan
  const handleMouseDown = (e: React.MouseEvent) => {
    if (scale <= 1) return;
    setIsDragging(true);
    setDragStart({
      x: e.clientX - position.x,
      y: e.clientY - position.y,
    });
  };

  const panTo = (clientX: number, clientY: number, viewport: HTMLElement) => {
    // The image can be dragged by the part of it that sticks out of the viewport, never further.
    const maxX = (viewport.clientWidth * (scale - 1)) / 2;
    const maxY = (viewport.clientHeight * (scale - 1)) / 2;
    setPosition({
      x: Math.max(Math.min(clientX - dragStart.x, maxX), -maxX),
      y: Math.max(Math.min(clientY - dragStart.y, maxY), -maxY),
    });
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    if (!isDragging || scale <= 1) return;
    panTo(e.clientX, e.clientY, e.currentTarget as HTMLElement);
  };

  // One finger pans a zoomed image; the + / - buttons and a double tap zoom.
  const handleTouchStart = (e: React.TouchEvent) => {
    if (scale <= 1 || e.touches.length !== 1) return;
    setIsDragging(true);
    setDragStart({ x: e.touches[0].clientX - position.x, y: e.touches[0].clientY - position.y });
  };

  const handleTouchMove = (e: React.TouchEvent) => {
    if (!isDragging || scale <= 1 || e.touches.length !== 1) return;
    panTo(e.touches[0].clientX, e.touches[0].clientY, e.currentTarget as HTMLElement);
  };

  const handleMouseUp = () => {
    setIsDragging(false);
  };

  useEffect(() => {
    if (!isDragging) return;
    const stop = () => setIsDragging(false);
    window.addEventListener("mouseup", stop);
    window.addEventListener("touchend", stop);
    window.addEventListener("blur", stop);
    return () => {
      window.removeEventListener("mouseup", stop);
      window.removeEventListener("touchend", stop);
      window.removeEventListener("blur", stop);
    };
  }, [isDragging]);

  // Keyboard navigation & zoom shortcuts
  useEffect(() => {
    if (!isOpen) return;

    const trigger = document.activeElement as HTMLElement | null;
    containerRef.current?.querySelector<HTMLElement>('button[aria-label="Close zoom viewer"]')?.focus();

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Tab" && containerRef.current) {
        const items = Array.from(containerRef.current.querySelectorAll<HTMLElement>("button:not([disabled]), [href], input, [tabindex]:not([tabindex='-1'])"));
        if (items.length === 0) return;
        const first = items[0];
        const last = items[items.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        } else if (!containerRef.current.contains(document.activeElement)) {
          e.preventDefault();
          first.focus();
        }
        return;
      }
      if (e.key === "Escape") {
        onClose();
      } else if (e.key === "ArrowLeft") {
        handlePrevImage();
      } else if (e.key === "ArrowRight") {
        handleNextImage();
      } else if (e.key === "+" || e.key === "=") {
        handleZoomIn();
      } else if (e.key === "-" || e.key === "_") {
        handleZoomOut();
      } else if (e.key === "0") {
        handleResetZoom();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      trigger?.focus?.();      // back to the button that opened the viewer
    };
  }, [isOpen, onClose, handlePrevImage, handleNextImage, handleZoomIn, handleZoomOut, handleResetZoom]);

  // Lock body scroll while modal is open
  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [isOpen]);

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      containerRef.current?.requestFullscreen().catch(() => {});
      setIsFullscreen(true);
    } else {
      document.exitFullscreen().catch(() => {});
      setIsFullscreen(false);
    }
  };

  if (!isOpen) return null;

  const currentImage = images[currentIndex] || "";
  const optimizedUrl = getOptimizedImageUrl(currentImage, true);
  const hasMultiple = images.length > 1;

  return (
    <div
      ref={containerRef}
      role="dialog"
      aria-modal="true"
      aria-label="Zoomed product image"
      className="fixed inset-0 z-50 flex flex-col justify-between max-w-full overflow-hidden bg-black/95 backdrop-blur-2xl text-white select-none animate-in fade-in duration-200"
      onMouseUp={handleMouseUp}
    >
      {/* Top Header Controls Bar */}
      <div className="flex items-center justify-between px-4 sm:px-8 py-4 border-b border-white/10 bg-black/40 backdrop-blur-md z-30">
        <div className="flex items-center gap-3 overflow-hidden pr-4 min-w-0">
          <div className="flex flex-col min-w-0">
            <span className="hidden sm:block text-xs text-zinc-400 font-mono uppercase tracking-wider">
              High-Resolution Zoom &bull; {category || "Product Image"}
            </span>
            <h2 className="text-sm sm:text-base font-bold text-white truncate max-w-[40vw] sm:max-w-xl">
              {productTitle}
            </h2>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2 sm:gap-3 flex-shrink-0">
          {/* Zoom Level Indicator */}
          <div className="px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-mono font-bold text-zinc-200">
            {Math.round(scale * 100)}%
          </div>

          {/* Zoom In Button */}
          <button
            type="button"
            aria-label="Zoom in"
            onClick={handleZoomIn}
            disabled={scale >= 4}
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-full bg-white/10 hover:bg-white/20 disabled:opacity-40 text-white flex items-center justify-center border border-white/10 transition-all hover:scale-105 active:scale-95"
          >
            <ZoomIn className="w-4 h-4" />
          </button>

          {/* Zoom Out Button */}
          <button
            type="button"
            aria-label="Zoom out"
            onClick={handleZoomOut}
            disabled={scale <= 1}
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-full bg-white/10 hover:bg-white/20 disabled:opacity-40 text-white flex items-center justify-center border border-white/10 transition-all hover:scale-105 active:scale-95"
          >
            <ZoomOut className="w-4 h-4" />
          </button>

          {/* Reset Zoom Button */}
          <button
            type="button"
            aria-label="Reset zoom"
            onClick={handleResetZoom}
            disabled={scale === 1 && position.x === 0 && position.y === 0}
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-full bg-white/10 hover:bg-white/20 disabled:opacity-40 text-white flex items-center justify-center border border-white/10 transition-all hover:scale-105 active:scale-95"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>

          {/* Fullscreen Toggle */}
          <button
            type="button"
            aria-label="Toggle fullscreen"
            onClick={toggleFullscreen}
            className="hidden sm:flex w-9 h-9 rounded-full bg-white/10 hover:bg-white/20 text-white items-center justify-center border border-white/10 transition-all hover:scale-105 active:scale-95"
          >
            {isFullscreen ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>

          {/* Close Modal Button */}
          <button
            type="button"
            aria-label="Close zoom viewer"
            onClick={onClose}
            className="w-11 h-11 sm:w-9 sm:h-9 rounded-full bg-rose-500/20 hover:bg-rose-500/40 text-rose-300 border border-rose-500/30 flex items-center justify-center transition-all hover:scale-105 active:scale-95 ml-2"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Main Center Image Viewport */}
      <div
        className="relative flex-1 flex items-center justify-center overflow-hidden p-4 sm:p-8"
        onWheel={handleWheel}
        onMouseDownCapture={(e) => { downAt.current = { x: e.clientX, y: e.clientY }; }}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleMouseUp}
        style={{
          touchAction: scale > 1 ? "none" : "pan-y",
          cursor: scale > 1 ? (isDragging ? "grabbing" : "zoom-out") : "zoom-in",
        }}
      >
        {/* Navigation Chevron - Left */}
        {hasMultiple && (
          <button
            type="button"
            aria-label="Previous image"
            onClick={(e) => {
              e.stopPropagation();
              handlePrevImage();
            }}
            className="absolute left-4 sm:left-8 top-1/2 -translate-y-1/2 z-30 w-12 h-12 rounded-full bg-black/60 hover:bg-black/90 text-white border border-white/20 backdrop-blur-md flex items-center justify-center shadow-2xl transition-all hover:scale-110 active:scale-95"
          >
            <ChevronLeft className="w-6 h-6" />
          </button>
        )}

        {/* Main Scaled Image */}
        <div
          className="relative max-w-full max-h-full flex items-center justify-center transition-transform duration-100 ease-out"
          style={{
            transform: `translate(${position.x}px, ${position.y}px) scale(${scale})`,
          }}
          onClick={handleImageClick}
        >
          <img
            ref={imageRef}
            src={optimizedUrl || currentImage}
            alt={`${productTitle} - view ${currentIndex + 1}`}
            className="max-h-[75vh] sm:max-h-[82vh] max-w-[90vw] object-contain filter drop-shadow-2xl pointer-events-none"
            draggable={false}
          />
        </div>

        {/* Navigation Chevron - Right */}
        {hasMultiple && (
          <button
            type="button"
            aria-label="Next image"
            onClick={(e) => {
              e.stopPropagation();
              handleNextImage();
            }}
            className="absolute right-4 sm:right-8 top-1/2 -translate-y-1/2 z-30 w-12 h-12 rounded-full bg-black/60 hover:bg-black/90 text-white border border-white/20 backdrop-blur-md flex items-center justify-center shadow-2xl transition-all hover:scale-110 active:scale-95"
          >
            <ChevronRight className="w-6 h-6" />
          </button>
        )}
      </div>

      {/* Footer Strip with Thumbnails & Shortcuts Guide */}
      <div className="px-4 sm:px-8 py-3 border-t border-white/10 bg-black/60 backdrop-blur-md flex flex-col sm:flex-row items-center justify-between gap-3 z-30">
        {/* Keyboard / Mouse Navigation Hints */}
        <div className="text-[11px] text-zinc-400 font-mono hidden sm:flex items-center gap-3">
          <span>&bull; Scroll to Zoom</span>
          <span>&bull; Drag to Pan</span>
          <span>&bull; Double-click to Toggle 2.5x</span>
          <span>&bull; Left/Right Arrows to Navigate</span>
          <span>&bull; Esc to Close</span>
        </div>

        {/* Thumbnail Strip */}
        {hasMultiple ? (
          <div className="flex items-center gap-2 overflow-x-auto max-w-full py-1">
            {images.map((imgUrl, idx) => (
              <button
                key={imgUrl}
                type="button"
                aria-label={`Switch to image ${idx + 1}`}
                onClick={() => setCurrentIndex(idx)}
                className={`relative w-12 h-12 sm:w-14 sm:h-14 rounded-xl overflow-hidden border p-1 transition-all flex-shrink-0 ${
                  idx === currentIndex
                    ? "border-emerald-400 ring-2 ring-emerald-400/40 bg-white/10 scale-105"
                    : "border-white/15 opacity-60 hover:opacity-100 hover:border-white/40 bg-black/40"
                }`}
              >
                <img
                  src={getOptimizedImageUrl(imgUrl, true)}
                  alt={`Thumbnail ${idx + 1}`}
                  className="w-full h-full object-contain filter drop-shadow-sm"
                />
              </button>
            ))}
          </div>
        ) : (
          <div className="text-xs text-zinc-500 font-mono">1 / 1 High Resolution Photo</div>
        )}

        {/* Image Counter Badge */}
        {hasMultiple && (
          <div className="px-3 py-1 rounded-full bg-white/10 border border-white/15 text-xs font-mono font-bold text-zinc-300">
            {currentIndex + 1} / {images.length}
          </div>
        )}
      </div>
    </div>
  );
};
