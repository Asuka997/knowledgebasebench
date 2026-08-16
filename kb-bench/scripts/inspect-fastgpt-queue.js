// Inspect FastGPT's ingestion queue.
//
// The queue stalling while the embedding server sits idle points at something
// inside FastGPT rather than at the model, so this looks at what the queued
// items actually are and whether any of them are carrying an error.

const c = db.dataset_trainings;

print("total queued: " + c.countDocuments({}));

c.aggregate([{ $group: { _id: "$mode", n: { $sum: 1 } } }]).forEach(function (r) {
  print("  mode " + r._id + ": " + r.n);
});

const withError = c.countDocuments({ errorMsg: { $exists: true, $ne: null } });
print("carrying an error: " + withError);

const sample = c.findOne({ errorMsg: { $exists: true, $ne: null } });
if (sample) {
  print("sample error: " + String(sample.errorMsg).slice(0, 200));
}

const locked = c.countDocuments({ lockTime: { $gt: new Date(Date.now() - 600000) } });
print("locked in the last 10 min: " + locked);

const oldest = c.find({}).sort({ _id: 1 }).limit(1).toArray()[0];
if (oldest) {
  print("oldest item mode=" + oldest.mode +
        " retry=" + oldest.retryCount +
        " model=" + oldest.model);
}

print("collections: " + db.dataset_collections.countDocuments({}));
print("stored chunks: " + db.dataset_datas.countDocuments({}));
