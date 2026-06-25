import React from 'react'
import {
  DndContext,
  closestCenter,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import {
  SortableContext,
  useSortable,
  horizontalListSortingStrategy,
  arrayMove,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import './ImageGrid.css'

/* ── Single sortable thumbnail ─────────────────────────────────────────────── */
function SortableThumb({ img, ordinalIndex, onRemove, disabled }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: img.index, disabled })

  const style = {
    transform : CSS.Transform.toString(transform),
    transition,
    opacity   : isDragging ? 0.5 : 1,
    zIndex    : isDragging ? 50   : 'auto',
  }

  return (
    <div ref={setNodeRef} style={style} className={`thumb ${isDragging ? 'dragging' : ''}`}>
      <div className="thumb-order mono">{ordinalIndex + 1}</div>
      <img src={img.preview} alt={img.filename} />
      <div className="thumb-info mono">{img.filename.length > 16
        ? img.filename.slice(0, 13) + '…'
        : img.filename}
      </div>
      {!disabled && (
        <button
          className="thumb-remove"
          onClick={() => onRemove(img.index)}
          title="Remove"
        >×</button>
      )}
      {/* Drag handle (the whole card is draggable) */}
      <div
        className="drag-handle"
        {...attributes}
        {...listeners}
        title="Drag to reorder"
      >⠿</div>
    </div>
  )
}

/* ── ImageGrid ─────────────────────────────────────────────────────────────── */
export default function ImageGrid({ images, order, onReorder, onRemove, disabled }) {
  const sensors = useSensors(useSensor(PointerSensor, {
    activationConstraint: { distance: 6 },
  }))

  // The items array by index (not reordered images array, just indices)
  const orderedImages = order.map(i => images[i]).filter(Boolean)

  const handleDragEnd = (event) => {
    const { active, over } = event
    if (!over || active.id === over.id) return

    const oldIdx = order.indexOf(active.id)
    const newIdx = order.indexOf(over.id)
    onReorder(arrayMove(order, oldIdx, newIdx))
  }

  return (
    <div className="card">
      <div className="card-title">② Arrange Slices</div>
      <p className="grid-hint">Drag to set reconstruction order (top→bottom / front→back)</p>

      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        onDragEnd={handleDragEnd}
      >
        <SortableContext
          items={order}
          strategy={horizontalListSortingStrategy}
        >
          <div className="thumb-grid">
            {orderedImages.map((img, i) => (
              <SortableThumb
                key={img.index}
                img={img}
                ordinalIndex={i}
                onRemove={() => {
                  // Map img.index back; remove from order too
                  const newOrder = order.filter(o => o !== img.index)
                  // Remap indices
                  onRemove(img.index)
                  onReorder(newOrder.map((_, j) => j))
                }}
                disabled={disabled}
              />
            ))}
          </div>
        </SortableContext>
      </DndContext>

      <p className="slice-count mono">
        {images.length} slice{images.length !== 1 ? 's' : ''} · order locked ✓
      </p>
    </div>
  )
}
