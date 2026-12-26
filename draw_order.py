from bisect import bisect_left

#region Longest Run

def find_longest_increasing_run(values):
    tail_values = []
    tail_positions = []
    previous_positions = []
    for position, value in enumerate(values):
        length = bisect_left(tail_values, value)
        previous_position = tail_positions[length - 1] if length > 0 else None
        previous_positions.append(previous_position)
        if length == len(tail_values):
            tail_values.append(value)
            tail_positions.append(position)
        else:
            tail_values[length] = value
            tail_positions[length] = position
    run = []
    position = tail_positions[-1] if tail_positions else None
    while position is not None:
        run.append(position)
        position = previous_positions[position]
    return run[::-1]

#endregion

#region Arrangement

def filter_visible(order, visibility):
    return [name for name in order if visibility[name]]

def find_moved_names(setup_order, visible_order):
    setup_indices = { name: index for index, name in enumerate(setup_order) }
    kept_positions = find_longest_increasing_run([setup_indices[name] for name in visible_order])
    kept_names = { visible_order[position] for position in kept_positions }
    return { name for name in visible_order if name not in kept_names }

def group_moved_names(visible_order, moved_names):
    moved_names_by_anchor = {}
    anchor = None
    for name in visible_order:
        if name in moved_names:
            moved_names_by_anchor.setdefault(anchor, []).append(name)
        else:
            anchor = name
    return moved_names_by_anchor

def arrange_order(setup_order, visible_order):
    moved_names = find_moved_names(setup_order, visible_order)
    moved_names_by_anchor = group_moved_names(visible_order, moved_names)
    arranged_order = list(moved_names_by_anchor.get(None, []))
    for name in setup_order:
        if name not in moved_names:
            arranged_order.append(name)
            arranged_order.extend(moved_names_by_anchor.get(name, []))
    return arranged_order, moved_names

def calculate_offsets(setup_order, arranged_order, moved_names):
    arranged_indices = { name: index for index, name in enumerate(arranged_order) }
    return [(name, arranged_indices[name] - setup_index) for setup_index, name in enumerate(setup_order) if name in moved_names]

#endregion
