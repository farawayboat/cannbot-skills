function quickSort(arr) {
    if (arr.length <= 1) {
        return arr;
    }

    const pivot = arr[Math.floor(arr.length / 2)];
    const left = [];
    const right = [];
    const equal = [];

    for (let i = 0; i < arr.length; i++) {
        if (arr[i] < pivot) {
            left.push(arr[i]);
        } else if (arr[i] > pivot) {
            right.push(arr[i]);
        } else {
            equal.push(arr[i]);
        }
    }

    return [...quickSort(left), ...equal, ...quickSort(right)];
}

// Example usage
const array = [3, 6, 8, 10, 1, 2, 1];
console.log(quickSort(array)); // Output: [1, 1, 2, 3, 6, 8, 10]