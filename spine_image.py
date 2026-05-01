from . import spine_utilities

def export_spine_image_from_polygon(geometry, polygon):
  origin_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[0]].co
  x_axis_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[1]].co
  y_axis_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[3]].co
  width_3d = (x_axis_vertex - origin_vertex).length
  height_3d = (y_axis_vertex - origin_vertex).length
  width = spine_utilities.scale_value(width_3d)
  height = spine_utilities.scale_value(height_3d)
  return width, height
